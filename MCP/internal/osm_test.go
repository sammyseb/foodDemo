package internal

import (
	"context"
	"net/http"
	"net/http/httptest"
	"net/url"
	"strings"
	"sync"
	"testing"

	"github.com/mark3labs/mcp-go/mcp"
)

// fakeNominatim stands in for Nominatim's /search endpoint.
type fakeNominatim struct {
	server *httptest.Server

	mu         sync.Mutex
	requests   []url.Values
	userAgents []string
	places     map[string]string // q -> geocode JSON
}

const seattleGeocode = `[{"osm_type":"relation","osm_id":237385,"lat":"47.6038","lon":"-122.3301","name":"Seattle","category":"boundary","type":"administrative","boundingbox":["47.48","47.73","-122.46","-122.22"]}]`

// Nearby list: an Italian place, a Thai place, an unnamed place, and a shop.
const nearbyRestaurants = `[
 {"osm_type":"node","osm_id":1,"lat":"47.61","lon":"-122.33","name":"Pasta Place","category":"amenity","type":"restaurant",
  "address":{"house_number":"12","road":"Pike Street","city":"Seattle","postcode":"98101"},
  "extratags":{"cuisine":"italian;pizza","opening_hours":"Mo-Su 11:00-22:00","website":"https://pasta.example"}},
 {"osm_type":"node","osm_id":2,"lat":"47.60","lon":"-122.32","name":"Thai Garden","category":"amenity","type":"restaurant","extratags":{"cuisine":"thai"}},
 {"osm_type":"node","osm_id":3,"lat":"47.60","lon":"-122.32","name":"","category":"amenity","type":"restaurant"},
 {"osm_type":"node","osm_id":4,"lat":"47.60","lon":"-122.32","name":"Italian Grocer","category":"shop","type":"deli","extratags":{"cuisine":"italian"}}
]`

// Free-text "italian restaurant" list: one already found nearby, one new.
const italianByText = `[
 {"osm_type":"node","osm_id":1,"lat":"47.61","lon":"-122.33","name":"Pasta Place","category":"amenity","type":"restaurant","extratags":{"cuisine":"italian"}},
 {"osm_type":"way","osm_id":9,"lat":"47.66","lon":"-122.35","name":"Trattoria Nine","category":"amenity","type":"restaurant","extratags":{"cuisine":"italian"}}
]`

func newFakeNominatim(t *testing.T) *fakeNominatim {
	f := &fakeNominatim{places: map[string]string{"Seattle": seattleGeocode}}
	f.server = httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		q := r.URL.Query()
		f.mu.Lock()
		f.requests = append(f.requests, q)
		f.userAgents = append(f.userAgents, r.Header.Get("User-Agent"))
		f.mu.Unlock()
		switch {
		case q.Get("amenity") != "":
			w.Write([]byte(nearbyRestaurants))
		case q.Get("q") == "italian restaurant":
			w.Write([]byte(italianByText))
		case f.places[q.Get("q")] != "":
			w.Write([]byte(f.places[q.Get("q")]))
		default:
			w.Write([]byte(`[]`))
		}
	}))
	t.Cleanup(f.server.Close)
	return f
}

func (f *fakeNominatim) client() *OSMClient {
	c := NewOSMClient()
	c.NominatimURL = f.server.URL
	c.MinInterval = 0
	return c
}

func names(places []OSMPlace) []string {
	out := []string{}
	for _, p := range places {
		out = append(out, p.Name)
	}
	return out
}

func TestOSMSearchWithCuisine(t *testing.T) {
	f := newFakeNominatim(t)
	places, err := f.client().SearchRestaurants(context.Background(), "Seattle", " Italian ", "", 0, 0)
	if err != nil {
		t.Fatal(err)
	}

	// Nearby Italian match first, then the new free-text match; the Thai place,
	// the unnamed place, the shop and the duplicate are left out.
	if got := names(places); strings.Join(got, "|") != "Pasta Place|Trattoria Nine" {
		t.Fatalf("got %v", got)
	}
	p := places[0]
	if p.Address != "12 Pike Street, Seattle, 98101" || p.Cuisine != "italian, pizza" ||
		p.OpeningHours != "Mo-Su 11:00-22:00" || p.Website != "https://pasta.example" {
		t.Errorf("details not mapped: %+v", p)
	}
	if places[1].OSMURL != "https://www.openstreetmap.org/way/9" {
		t.Errorf("OSMURL = %q", places[1].OSMURL)
	}

	if len(f.requests) != 3 {
		t.Fatalf("want geocode + nearby + free-text requests, got %d", len(f.requests))
	}
	nearby, byText := f.requests[1], f.requests[2]
	if nearby.Get("amenity") != "restaurant" || nearby.Get("bounded") != "1" || nearby.Get("extratags") != "1" {
		t.Errorf("nearby request: %v", nearby)
	}
	// Nearby uses the 2 km default radius; free text uses the whole city's box.
	if !strings.HasPrefix(nearby.Get("viewbox"), "-122.35") {
		t.Errorf("nearby viewbox should be about 2 km around the centre: %s", nearby.Get("viewbox"))
	}
	if byText.Get("viewbox") != "-122.460000,47.730000,-122.220000,47.480000" {
		t.Errorf("free-text viewbox should be the city's bounding box: %s", byText.Get("viewbox"))
	}
	for _, ua := range f.userAgents {
		if ua != DefaultOSMUserAgent {
			t.Errorf("User-Agent = %q; Nominatim requires an identifying one", ua)
		}
	}
}

func TestOSMSearchWithoutCuisineListsNearbyOnly(t *testing.T) {
	f := newFakeNominatim(t)
	places, err := f.client().SearchRestaurants(context.Background(), "Seattle", "", "", 0, 0)
	if err != nil {
		t.Fatal(err)
	}
	if got := names(places); strings.Join(got, "|") != "Pasta Place|Thai Garden" {
		t.Fatalf("got %v", got)
	}
	if len(f.requests) != 2 {
		t.Errorf("no free-text search expected without a cuisine, got %d requests", len(f.requests))
	}
}

func TestOSMSearchLimitAndPlaceType(t *testing.T) {
	f := newFakeNominatim(t)
	places, err := f.client().SearchRestaurants(context.Background(), "Seattle", "", "nightclub", 99999, 1)
	if err != nil {
		t.Fatal(err)
	}
	if len(places) != 1 {
		t.Errorf("limit not applied: %v", names(places))
	}
	if got := f.requests[1].Get("amenity"); got != "restaurant" {
		t.Errorf("unknown place type should fall back to restaurant, got %q", got)
	}
}

func TestOSMGeocode(t *testing.T) {
	f := newFakeNominatim(t)
	c := f.client()

	for i := 0; i < 2; i++ {
		if _, err := c.Geocode(context.Background(), " Seattle ", 2000); err != nil {
			t.Fatal(err)
		}
	}
	if len(f.requests) != 1 {
		t.Errorf("geocoded %d times, want 1 (cached)", len(f.requests))
	}

	area, err := c.Geocode(context.Background(), "40.7128, -74.0060", 1000)
	if err != nil || area.Lat != 40.7128 || area.Lon != -74.006 || area.North <= area.Lat {
		t.Errorf("coordinates not parsed into an area: %+v %v", area, err)
	}
	if len(f.requests) != 1 {
		t.Errorf("coordinates should not be looked up")
	}

	if _, err := c.Geocode(context.Background(), "Nowhereville", 1000); err == nil || !strings.Contains(err.Error(), "Nowhereville") {
		t.Errorf("expected a not-found error naming the place, got %v", err)
	}
}

func TestOSMHTTPErrorIsReturned(t *testing.T) {
	ts := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		http.Error(w, "slow down", http.StatusTooManyRequests)
	}))
	defer ts.Close()
	c := NewOSMClient()
	c.NominatimURL, c.MinInterval = ts.URL, 0

	_, err := c.SearchRestaurants(context.Background(), "Seattle", "", "", 0, 0)
	if err == nil || !strings.Contains(err.Error(), "HTTP 429") {
		t.Fatalf("expected the HTTP status in the error, got %v", err)
	}
}

func TestNormalizeCuisine(t *testing.T) {
	for in, want := range map[string]string{" Thai ": "thai", `ital"ian];`: "italian", "Fast  Food": "fast food", "": ""} {
		if got := normalizeCuisine(in); got != want {
			t.Errorf("normalizeCuisine(%q) = %q, want %q", in, got, want)
		}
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
	f := newFakeNominatim(t)
	t.Setenv("OSM_NOMINATIM_URL", f.server.URL)
	t.Setenv("GOOGLE_API_KEY", "")
	t.Setenv("HOME", t.TempDir())

	client := NewOSMClient()
	client.MinInterval = 0
	s := MCPServer("")
	AddOSMTool(s, client) // replace the default client with one that doesn't wait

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
	if res.IsError || !strings.Contains(text, "Pasta Place") || !strings.Contains(text, "Trattoria Nine") {
		t.Errorf("unexpected result (isError=%v): %s", res.IsError, text)
	}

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
