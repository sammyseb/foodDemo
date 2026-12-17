package internal

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	"github.com/mark3labs/mcp-go/mcp"
)

func TestRestaurantFromOSM(t *testing.T) {
	r := RestaurantFromOSM(OSMPlace{
		Name: "Pasta Place", Address: "12 Pike Street, Seattle", Cuisine: "italian, pizza",
		OpeningHours: "Mo-Fr 11:00-22:00; Sa 12:00-23:00", Website: "https://pasta.example",
		Lat: 47.61, Lon: -122.33, OSMURL: "https://www.openstreetmap.org/node/1",
	})
	if r.ID != "osm:node/1" || r.Source != "openstreetmap" || r.MapURL != "https://www.openstreetmap.org/node/1" {
		t.Errorf("identity fields: %+v", r)
	}
	if strings.Join(r.Cuisine, "|") != "italian|pizza" || len(r.OpeningHours) != 2 {
		t.Errorf("lists not split: %+v", r)
	}
	if r.Rating != 0 || r.PhotoURL != "" {
		t.Errorf("OpenStreetMap has no ratings or photos: %+v", r)
	}
}

// fakeGoogle stands in for the Places API: search plus photo media lookups.
func fakeGoogle(t *testing.T) *httptest.Server {
	ts := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("X-Goog-Api-Key") != "test-key" {
			http.Error(w, "bad key", http.StatusForbidden)
			return
		}
		switch {
		case r.URL.Path == "/places:searchText":
			w.Write([]byte(`{"places":[{
				"id":"abc","displayName":{"text":"Trattoria"},"formattedAddress":"1 Main St",
				"rating":4.6,"userRatingCount":321,"priceLevel":"PRICE_LEVEL_MODERATE",
				"types":["italian_restaurant","restaurant"],"location":{"latitude":47.6,"longitude":-122.3},
				"googleMapsUri":"https://maps.google.com/?cid=1","websiteUri":"https://trattoria.example",
				"nationalPhoneNumber":"(206) 555-0100",
				"regularOpeningHours":{"weekdayDescriptions":["Monday: 11 AM-10 PM"]},
				"photos":[{"name":"places/abc/photos/p1"}]
			},{"id":"def","displayName":{"text":"No Photo"}}]}`))
		case strings.HasSuffix(r.URL.Path, "/photos/p1/media"):
			if r.URL.Query().Get("skipHttpRedirect") != "true" {
				t.Errorf("photo lookup should ask for a URL, not the image")
			}
			w.Write([]byte(`{"photoUri":"https://photos.example/p1.jpg"}`))
		default:
			http.NotFound(w, r)
		}
	}))
	t.Cleanup(ts.Close)
	return ts
}

func TestGoogleResultsWithPhotos(t *testing.T) {
	ts := fakeGoogle(t)
	c := NewGooglePlacesClient("test-key")
	c.BaseURL = ts.URL

	results, err := c.SearchText("italian in Seattle")
	if err != nil {
		t.Fatal(err)
	}
	c.ResolvePhotoURIs(results, 6)
	r := RestaurantFromGoogle(results[0])

	want := Restaurant{
		ID: "google:abc", Name: "Trattoria", Address: "1 Main St", Lat: 47.6, Lon: -122.3,
		Cuisine: []string{"italian"}, OpeningHours: []string{"Monday: 11 AM-10 PM"},
		Website: "https://trattoria.example", Phone: "(206) 555-0100", MapURL: "https://maps.google.com/?cid=1",
		Rating: 4.6, ReviewCount: 321, PriceLevel: 2, PhotoURL: "https://photos.example/p1.jpg", Source: "google",
	}
	gotJSON, _ := json.Marshal(r)
	wantJSON, _ := json.Marshal(want)
	if string(gotJSON) != string(wantJSON) {
		t.Errorf("got  %s\nwant %s", gotJSON, wantJSON)
	}
	if RestaurantFromGoogle(results[1]).PhotoURL != "" {
		t.Errorf("a place without photos should have no photo URL")
	}
	if strings.Contains(r.PhotoURL, "test-key") {
		t.Errorf("the photo URL must not contain the API key")
	}

	text := FormatGoogleResults(results)
	for _, want := range []string{"Rating: 4.6 (321 reviews)", "Price: $$", "Map: https://maps.google.com/?cid=1"} {
		if !strings.Contains(text, want) {
			t.Errorf("text missing %q:\n%s", want, text)
		}
	}
}

func TestToolsReturnStructuredContent(t *testing.T) {
	nominatim := newFakeNominatim(t)
	google := fakeGoogle(t)
	t.Setenv("OSM_NOMINATIM_URL", nominatim.server.URL)
	t.Setenv("GOOGLE_PLACES_API_URL", google.URL)
	t.Setenv("GOOGLE_API_KEY", "test-key")
	t.Setenv("HOME", t.TempDir())

	s := MCPServer("")
	osmClient := NewOSMClient()
	osmClient.MinInterval = 0
	AddOSMTool(s, osmClient)

	call := func(tool string, args map[string]any) SearchResults {
		req := mcp.CallToolRequest{}
		req.Params.Name = tool
		req.Params.Arguments = args
		res, err := s.GetTool(tool).Handler(context.Background(), req)
		if err != nil || res.IsError {
			t.Fatalf("%s failed: %v %+v", tool, err, res)
		}
		// Round-trip through JSON, as an MCP client receives it.
		raw, _ := json.Marshal(res.StructuredContent)
		var out SearchResults
		if err := json.Unmarshal(raw, &out); err != nil {
			t.Fatal(err)
		}
		return out
	}

	osm := call("osm_restaurant_search", map[string]any{"location": "Seattle", "cuisine": "italian"})
	if osm.Source != "openstreetmap" || len(osm.Restaurants) != 2 || osm.Restaurants[0].Name != "Pasta Place" ||
		!strings.Contains(osm.Attribution, "OpenStreetMap contributors") {
		t.Errorf("osm structured content: %+v", osm)
	}

	g := call("google_places_search", map[string]any{"query": "italian in Seattle"})
	if g.Source != "google" || len(g.Restaurants) != 2 || g.Restaurants[0].PhotoURL == "" || g.Restaurants[0].Rating != 4.6 {
		t.Errorf("google structured content: %+v", g)
	}
}
