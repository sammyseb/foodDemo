package internal

import (
	"context"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"

	"github.com/mark3labs/mcp-go/mcp"
)

// fakeOSM stands in for Nominatim and Overpass.
type fakeOSM struct {
	server         *httptest.Server
	geocodeCalls   atomic.Int32
	lastQuery      string
	lastUserAgent  string
	geocodeResults string
}

func newFakeOSM(t *testing.T) *fakeOSM {
	f := &fakeOSM{geocodeResults: `[{"lat":"47.6038","lon":"-122.3301","display_name":"Seattle"}]`}
	mux := http.NewServeMux()
	mux.HandleFunc("/search", func(w http.ResponseWriter, r *http.Request) {
		f.geocodeCalls.Add(1)
		f.lastUserAgent = r.Header.Get("User-Agent")
		w.Write([]byte(f.geocodeResults))
	})
	mux.HandleFunc("/interpreter", func(w http.ResponseWriter, r *http.Request) {
		r.ParseForm()
		f.lastQuery = r.PostForm.Get("data")
		w.Write([]byte(`{"elements":[
			{"type":"node","id":1,"lat":47.61,"lon":-122.33,"tags":{"amenity":"restaurant","name":"Pasta Place","cuisine":"italian;pizza","addr:housenumber":"12","addr:street":"Pike St","addr:city":"Seattle","opening_hours":"Mo-Su 11:00-22:00","website":"https://pasta.example"}},
			{"type":"way","id":2,"center":{"lat":47.62,"lon":-122.34},"tags":{"amenity":"restaurant","name":"Trattoria Two","cuisine":"italian"}},
			{"type":"node","id":3,"lat":47.6,"lon":-122.3,"tags":{"amenity":"restaurant"}}
		]}`))
	})
	f.server = httptest.NewServer(mux)
	t.Cleanup(f.server.Close)
	return f
}

func (f *fakeOSM) client() *OSMClient {
	c := NewOSMClient()
	c.NominatimURL = f.server.URL
	c.OverpassURL = f.server.URL + "/interpreter"
	return c
}

func TestOSMSearchRestaurants(t *testing.T) {
	f := newFakeOSM(t)
	places, err := f.client().SearchRestaurants(context.Background(), "Seattle", "Italian", "", 0, 0)
	if err != nil {
		t.Fatalf("SearchRestaurants: %v", err)
	}

	// The unnamed place is dropped; the way uses its centre point.
	if len(places) != 2 {
		t.Fatalf("got %d places, want 2: %+v", len(places), places)
	}
	p := places[0]
	if p.Name != "Pasta Place" || p.Address != "12 Pike St, Seattle" || p.Cuisine != "italian, pizza" {
		t.Errorf("unexpected first place: %+v", p)
	}
	if p.OSMURL != "https://www.openstreetmap.org/node/1" {
		t.Errorf("OSMURL = %q", p.OSMURL)
	}
	if places[1].Lat != 47.62 || places[1].OSMURL != "https://www.openstreetmap.org/way/2" {
		t.Errorf("way not mapped from its centre: %+v", places[1])
	}

	// The query searches around the geocoded point, with the cuisine filter and defaults.
	for _, want := range []string{`["cuisine"~"italian",i]`, "around:2000,47.603800,-122.330100", "out center 10;"} {
		if !strings.Contains(f.lastQuery, want) {
			t.Errorf("Overpass query %q is missing %q", f.lastQuery, want)
		}
	}
	if f.lastUserAgent != DefaultOSMUserAgent {
		t.Errorf("User-Agent = %q, Nominatim requires an identifying one", f.lastUserAgent)
	}
}

func TestOSMGeocodeCachesAndAcceptsCoordinates(t *testing.T) {
	f := newFakeOSM(t)
	c := f.client()

	for i := 0; i < 2; i++ {
		if _, _, err := c.Geocode(context.Background(), " Seattle "); err != nil {
			t.Fatal(err)
		}
	}
	if n := f.geocodeCalls.Load(); n != 1 {
		t.Errorf("geocoded %d times, want 1 (cached)", n)
	}

	lat, lon, err := c.Geocode(context.Background(), "40.7128, -74.0060")
	if err != nil || lat != 40.7128 || lon != -74.006 {
		t.Errorf("coordinates not parsed: %v %v %v", lat, lon, err)
	}
	if n := f.geocodeCalls.Load(); n != 1 {
		t.Errorf("coordinates should not be geocoded")
	}
}

func TestOSMUnknownPlaceIsAnError(t *testing.T) {
	f := newFakeOSM(t)
	f.geocodeResults = `[]`
	_, err := f.client().SearchRestaurants(context.Background(), "Nowhereville", "", "", 0, 0)
	if err == nil || !strings.Contains(err.Error(), "Nowhereville") {
		t.Fatalf("expected a not-found error naming the place, got %v", err)
	}
}

func TestBuildOverpassQuerySanitisesInput(t *testing.T) {
	q := BuildOverpassQuery(1, 2, 500, `ital"ian];out;`, "cafe", 5)
	if strings.Contains(q, `ital"ian`) || !strings.Contains(q, `["cuisine"~"italianout",i]`) {
		t.Errorf("cuisine not sanitised: %s", q)
	}
	if !strings.Contains(q, `["amenity"="cafe"]`) {
		t.Errorf("place type not applied: %s", q)
	}
	if q2 := BuildOverpassQuery(1, 2, 500, "", "nightclub", 5); !strings.Contains(q2, `["amenity"="restaurant"]`) {
		t.Errorf("unknown place type should fall back to restaurant: %s", q2)
	}
	if q3 := BuildOverpassQuery(1, 2, 500, "", "", 5); strings.Contains(q3, "cuisine") {
		t.Errorf("no cuisine filter expected: %s", q3)
	}
}

func TestOSMLimitsAreCapped(t *testing.T) {
	f := newFakeOSM(t)
	if _, err := f.client().SearchRestaurants(context.Background(), "Seattle", "", "", 999999, 500); err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(f.lastQuery, "around:10000,") || !strings.Contains(f.lastQuery, "out center 25;") {
		t.Errorf("radius/limit not capped: %s", f.lastQuery)
	}
}

func TestFormatOSMPlaces(t *testing.T) {
	out := FormatOSMPlaces([]OSMPlace{{Name: "Pasta Place", Address: "12 Pike St", OSMURL: "https://www.openstreetmap.org/node/1"}})
	for _, want := range []string{"Name: Pasta Place", "Address: 12 Pike St", "no ratings", "OpenStreetMap contributors"} {
		if !strings.Contains(out, want) {
			t.Errorf("output missing %q:\n%s", want, out)
		}
	}
	if empty := FormatOSMPlaces(nil); !strings.Contains(empty, "No results") || !strings.Contains(empty, "OpenStreetMap contributors") {
		t.Errorf("empty output: %s", empty)
	}
}

func TestMCPServerToolsDependOnGoogleKey(t *testing.T) {
	t.Setenv("HOME", t.TempDir()) // no config file
	t.Setenv("MCP_GOOGLE_PLACES_GOOGLE_API_KEY", "")

	t.Setenv("GOOGLE_API_KEY", "")
	tools := MCPServer("").ListTools()
	if _, ok := tools["osm_restaurant_search"]; !ok || len(tools) != 1 {
		t.Errorf("without a key, want only osm_restaurant_search, got %v", keys(tools))
	}

	t.Setenv("GOOGLE_API_KEY", "test-key")
	tools = MCPServer("").ListTools()
	if _, ok := tools["google_places_search"]; !ok || len(tools) != 2 {
		t.Errorf("with a key, want both tools, got %v", keys(tools))
	}
}

func TestOSMToolCall(t *testing.T) {
	f := newFakeOSM(t)
	t.Setenv("OSM_NOMINATIM_URL", f.server.URL)
	t.Setenv("OSM_OVERPASS_URL", f.server.URL+"/interpreter")
	t.Setenv("GOOGLE_API_KEY", "")
	t.Setenv("HOME", t.TempDir())

	s := MCPServer("")
	call := func(args map[string]any) *mcp.CallToolResult {
		req := mcp.CallToolRequest{}
		req.Params.Name = "osm_restaurant_search"
		req.Params.Arguments = args
		res, err := s.GetTool("osm_restaurant_search").Handler(context.Background(), req)
		if err != nil {
			t.Fatal(err)
		}
		return res
	}

	res := call(map[string]any{"location": "Seattle", "cuisine": "italian", "radius": float64(1500)})
	text := res.Content[0].(mcp.TextContent).Text
	if res.IsError || !strings.Contains(text, "Pasta Place") || !strings.Contains(f.lastQuery, "around:1500,") {
		t.Errorf("unexpected result (isError=%v): %s", res.IsError, text)
	}

	f.geocodeResults = `[]`
	res = call(map[string]any{"location": "Nowhereville"})
	if !res.IsError {
		t.Errorf("a failed search must be flagged as an error so the model doesn't invent results")
	}
}

func keys[V any](m map[string]V) []string {
	out := []string{}
	for k := range m {
		out = append(out, k)
	}
	return out
}
