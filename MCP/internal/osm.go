package internal

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"math"
	"net/http"
	"net/url"
	"os"
	"regexp"
	"strconv"
	"strings"
	"sync"
	"time"

	"github.com/mark3labs/mcp-go/mcp"
	"github.com/mark3labs/mcp-go/server"
)

// OpenStreetMap search: free, no API key.
//
// Everything goes through Nominatim, OpenStreetMap's public search service:
//  1. the place name is looked up to get its coordinates and bounding box;
//  2. eating places of the requested type within the search radius are
//     listed, and filtered by cuisine when one is given;
//  3. with a cuisine, a free-text search such as "thai restaurant" across the
//     whole place adds matches the nearby list missed.
//
// Nominatim's usage policy (https://operations.osmfoundation.org/policies/nominatim/)
// allows at most one request per second and requires a User-Agent that
// identifies the application. Results must credit "© OpenStreetMap
// contributors" (ODbL licence).

const (
	DefaultNominatimURL = "https://nominatim.openstreetmap.org"
	DefaultOSMUserAgent = "restaurant-mcp-demo/1.0"

	osmAttribution   = "Data © OpenStreetMap contributors (openstreetmap.org/copyright)"
	osmDefaultRadius = 2000
	osmMaxRadius     = 10000
	osmDefaultLimit  = 10
	osmMaxLimit      = 25
	nominatimMaxRows = 40 // Nominatim returns at most 40 results per request
)

// osmPlaceTypes maps the tool's place_type values to OSM amenity tags and the
// words used in a free-text search.
var osmPlaceTypes = map[string]string{
	"restaurant": "restaurant",
	"cafe":       "cafe",
	"fast_food":  "fast food",
	"bar":        "bar",
	"pub":        "pub",
	"ice_cream":  "ice cream",
	"food_court": "food court",
}

// OSMPlace is one restaurant (or cafe, bar...) found in OpenStreetMap.
type OSMPlace struct {
	Name         string
	Address      string
	Cuisine      string
	OpeningHours string
	Website      string
	Phone        string
	Lat, Lon     float64
	OSMURL       string
}

// osmArea is a geocoded place: its centre and bounding box.
type osmArea struct {
	Lat, Lon                 float64
	South, North, West, East float64
}

// OSMClient searches OpenStreetMap through Nominatim.
type OSMClient struct {
	NominatimURL string
	UserAgent    string
	HTTPClient   *http.Client
	// MinInterval is the minimum time between Nominatim requests (1s by policy).
	MinInterval time.Duration

	mu           sync.Mutex
	lastRequest  time.Time
	geocodeCache map[string]osmArea
}

// NewOSMClient creates a client. OSM_NOMINATIM_URL and OSM_USER_AGENT override
// the defaults. For anything beyond light use, set OSM_USER_AGENT to include
// contact details, as Nominatim's policy asks, or run your own Nominatim.
func NewOSMClient() *OSMClient {
	return &OSMClient{
		NominatimURL: strings.TrimRight(envOr("OSM_NOMINATIM_URL", DefaultNominatimURL), "/"),
		UserAgent:    envOr("OSM_USER_AGENT", DefaultOSMUserAgent),
		HTTPClient:   &http.Client{Timeout: 20 * time.Second},
		MinInterval:  time.Second,
		geocodeCache: map[string]osmArea{},
	}
}

func envOr(name, fallback string) string {
	if v := os.Getenv(name); v != "" {
		return v
	}
	return fallback
}

// nominatimResult is the subset of a Nominatim jsonv2 result used here.
type nominatimResult struct {
	OSMType     string            `json:"osm_type"`
	OSMID       int64             `json:"osm_id"`
	Lat         string            `json:"lat"`
	Lon         string            `json:"lon"`
	Name        string            `json:"name"`
	Category    string            `json:"category"`
	Type        string            `json:"type"`
	BoundingBox []string          `json:"boundingbox"`
	Address     map[string]string `json:"address"`
	ExtraTags   map[string]string `json:"extratags"`
}

var latLngPattern = regexp.MustCompile(`^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$`)

// Geocode finds a place by name, or parses "lat,lng" (whose area is then
// the search radius around it).
func (c *OSMClient) Geocode(ctx context.Context, location string, radius int) (osmArea, error) {
	if m := latLngPattern.FindStringSubmatch(location); m != nil {
		lat, _ := strconv.ParseFloat(m[1], 64)
		lon, _ := strconv.ParseFloat(m[2], 64)
		return boxAround(lat, lon, radius), nil
	}

	location = strings.TrimSpace(location)
	key := strings.ToLower(location)
	if key == "" {
		return osmArea{}, fmt.Errorf("location is required")
	}
	c.mu.Lock()
	area, ok := c.geocodeCache[key]
	c.mu.Unlock()
	if ok {
		return area, nil
	}

	results, err := c.search(ctx, url.Values{"q": {location}, "limit": {"1"}})
	if err != nil {
		return osmArea{}, fmt.Errorf("looking up %q: %w", location, err)
	}
	if len(results) == 0 {
		return osmArea{}, fmt.Errorf("could not find a place called %q", location)
	}
	r := results[0]
	lat, err1 := strconv.ParseFloat(r.Lat, 64)
	lon, err2 := strconv.ParseFloat(r.Lon, 64)
	if err1 != nil || err2 != nil {
		return osmArea{}, fmt.Errorf("looking up %q: bad coordinates in response", location)
	}
	area = boxAround(lat, lon, radius)
	if len(r.BoundingBox) == 4 {
		var bb [4]float64
		okBox := true
		for i, s := range r.BoundingBox {
			if bb[i], err = strconv.ParseFloat(s, 64); err != nil {
				okBox = false
			}
		}
		if okBox {
			area.South, area.North, area.West, area.East = bb[0], bb[1], bb[2], bb[3]
		}
	}

	c.mu.Lock()
	c.geocodeCache[key] = area
	c.mu.Unlock()
	return area, nil
}

// boxAround returns an area of radius metres around a point.
func boxAround(lat, lon float64, radius int) osmArea {
	dLat := float64(radius) / 111320
	dLon := float64(radius) / (111320 * math.Max(math.Cos(lat*math.Pi/180), 0.01))
	return osmArea{Lat: lat, Lon: lon, South: lat - dLat, North: lat + dLat, West: lon - dLon, East: lon + dLon}
}

func (a osmArea) viewbox() string {
	return fmt.Sprintf("%f,%f,%f,%f", a.West, a.North, a.East, a.South)
}

var cuisinePattern = regexp.MustCompile(`[^a-z ]`)

// normalizeCuisine keeps a cuisine to plain lowercase words, e.g. "Thai " -> "thai".
func normalizeCuisine(cuisine string) string {
	return strings.Join(strings.Fields(cuisinePattern.ReplaceAllString(strings.ToLower(cuisine), "")), " ")
}

// SearchRestaurants finds eating places of placeType (default "restaurant")
// within radius metres of a location, optionally only those serving cuisine.
func (c *OSMClient) SearchRestaurants(ctx context.Context, location, cuisine, placeType string, radius, limit int) ([]OSMPlace, error) {
	if radius <= 0 {
		radius = osmDefaultRadius
	}
	radius = min(radius, osmMaxRadius)
	if limit <= 0 {
		limit = osmDefaultLimit
	}
	limit = min(limit, osmMaxLimit)
	if _, ok := osmPlaceTypes[placeType]; !ok {
		placeType = "restaurant"
	}
	cuisine = normalizeCuisine(cuisine)

	area, err := c.Geocode(ctx, location, radius)
	if err != nil {
		return nil, err
	}
	near := boxAround(area.Lat, area.Lon, radius)

	common := url.Values{"bounded": {"1"}, "extratags": {"1"}, "addressdetails": {"1"}, "limit": {strconv.Itoa(nominatimMaxRows)}}

	nearby, err := c.search(ctx, with(common, "amenity", placeType, "viewbox", near.viewbox()))
	if err != nil {
		return nil, fmt.Errorf("searching OpenStreetMap: %w", err)
	}

	var byText []nominatimResult
	if cuisine != "" {
		q := cuisine + " " + osmPlaceTypes[placeType]
		byText, err = c.search(ctx, with(common, "q", q, "viewbox", area.viewbox()))
		if err != nil {
			return nil, fmt.Errorf("searching OpenStreetMap: %w", err)
		}
	}

	places := []OSMPlace{}
	seen := map[string]bool{}
	add := func(results []nominatimResult, mustMatchCuisine bool) {
		for _, r := range results {
			if len(places) >= limit {
				return
			}
			key := fmt.Sprintf("%s/%d", r.OSMType, r.OSMID)
			if r.Name == "" || r.Category != "amenity" || r.Type != placeType || seen[key] {
				continue
			}
			if mustMatchCuisine && !servesCuisine(r, cuisine) {
				continue
			}
			seen[key] = true
			places = append(places, toOSMPlace(r))
		}
	}
	// Nearby matches first, then wider free-text matches.
	add(nearby, cuisine != "")
	add(byText, false)
	return places, nil
}

func servesCuisine(r nominatimResult, cuisine string) bool {
	tag := strings.ToLower(r.ExtraTags["cuisine"])
	name := strings.ToLower(r.Name)
	for _, word := range strings.Fields(cuisine) {
		if strings.Contains(tag, word) || strings.Contains(name, word) {
			return true
		}
	}
	return false
}

func toOSMPlace(r nominatimResult) OSMPlace {
	lat, _ := strconv.ParseFloat(r.Lat, 64)
	lon, _ := strconv.ParseFloat(r.Lon, 64)
	t := r.ExtraTags
	return OSMPlace{
		Name:         r.Name,
		Address:      formatOSMAddress(r.Address),
		Cuisine:      strings.ReplaceAll(strings.ReplaceAll(t["cuisine"], ";", ", "), "_", " "),
		OpeningHours: t["opening_hours"],
		Website:      firstNonEmpty(t["website"], t["contact:website"]),
		Phone:        firstNonEmpty(t["phone"], t["contact:phone"]),
		Lat:          lat,
		Lon:          lon,
		OSMURL:       fmt.Sprintf("https://www.openstreetmap.org/%s/%d", r.OSMType, r.OSMID),
	}
}

func formatOSMAddress(a map[string]string) string {
	street := strings.TrimSpace(a["house_number"] + " " + a["road"])
	city := firstNonEmpty(a["city"], a["town"], a["village"], a["suburb"])
	parts := []string{}
	for _, p := range []string{street, city, a["postcode"]} {
		if p != "" {
			parts = append(parts, p)
		}
	}
	return strings.Join(parts, ", ")
}

func firstNonEmpty(values ...string) string {
	for _, v := range values {
		if v != "" {
			return v
		}
	}
	return ""
}

// with returns a copy of base with the given key/value pairs set.
func with(base url.Values, kv ...string) url.Values {
	out := url.Values{}
	for k, v := range base {
		out[k] = append([]string(nil), v...)
	}
	for i := 0; i+1 < len(kv); i += 2 {
		out.Set(kv[i], kv[i+1])
	}
	return out
}

// search calls Nominatim's /search, waiting as needed to stay within its
// one-request-per-second limit.
func (c *OSMClient) search(ctx context.Context, params url.Values) ([]nominatimResult, error) {
	params = with(params, "format", "jsonv2")

	c.mu.Lock()
	if wait := c.MinInterval - time.Since(c.lastRequest); wait > 0 {
		time.Sleep(wait)
	}
	c.lastRequest = time.Now()
	c.mu.Unlock()

	req, err := http.NewRequestWithContext(ctx, http.MethodGet, c.NominatimURL+"/search?"+params.Encode(), nil)
	if err != nil {
		return nil, err
	}
	req.Header.Set("User-Agent", c.UserAgent)
	req.Header.Set("Accept", "application/json")

	resp, err := c.HTTPClient.Do(req)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()
	body, err := io.ReadAll(resp.Body)
	if err != nil {
		return nil, err
	}
	if resp.StatusCode < 200 || resp.StatusCode > 299 {
		return nil, fmt.Errorf("HTTP %d: %s", resp.StatusCode, strings.TrimSpace(string(body[:min(300, len(body))])))
	}

	var results []nominatimResult
	if err := json.Unmarshal(body, &results); err != nil {
		return nil, fmt.Errorf("bad response: %w", err)
	}
	return results, nil
}

// FormatOSMPlaces renders search results as text for the model.
func FormatOSMPlaces(places []OSMPlace) string {
	if len(places) == 0 {
		return "No results found in OpenStreetMap. Try a larger radius, a nearby area, or no cuisine filter.\n\n" + osmAttribution
	}
	var b strings.Builder
	fmt.Fprintf(&b, "Found %d results (OpenStreetMap has no ratings or prices):\n\n", len(places))
	for _, p := range places {
		fmt.Fprintf(&b, "Name: %s\n", p.Name)
		if p.Address != "" {
			fmt.Fprintf(&b, "   Address: %s\n", p.Address)
		}
		if p.Cuisine != "" {
			fmt.Fprintf(&b, "   Cuisine: %s\n", p.Cuisine)
		}
		if p.OpeningHours != "" {
			fmt.Fprintf(&b, "   Opening hours: %s\n", p.OpeningHours)
		}
		if p.Website != "" {
			fmt.Fprintf(&b, "   Website: %s\n", p.Website)
		}
		if p.Phone != "" {
			fmt.Fprintf(&b, "   Phone: %s\n", p.Phone)
		}
		fmt.Fprintf(&b, "   Map: %s\n\n", p.OSMURL)
	}
	b.WriteString(osmAttribution)
	return b.String()
}

// AddOSMTool registers the free OpenStreetMap restaurant search tool.
func AddOSMTool(s *server.MCPServer, client *OSMClient) {
	tool := mcp.Tool{
		Name: "osm_restaurant_search",
		Description: `Find restaurants near a place using OpenStreetMap (free; no ratings or prices).
Give the location as a place name (e.g. "Capitol Hill, Seattle") or "latitude,longitude",
and optionally a cuisine (e.g. "italian", "sushi", "mexican").`,
		RawInputSchema: json.RawMessage(`{
			"type": "object",
			"properties": {
				"location": {"type": "string", "description": "City, neighbourhood or address, or 'latitude,longitude'"},
				"cuisine": {"type": "string", "description": "Optional cuisine, one word such as 'italian', 'thai', 'pizza' or 'vegan'"},
				"place_type": {"type": "string", "description": "restaurant (default), cafe, fast_food, bar, pub or ice_cream"},
				"radius": {"type": "integer", "description": "Search radius in metres around the place's centre (default 2000, max 10000)"},
				"limit": {"type": "integer", "description": "Maximum results (default 10, max 25)"}
			},
			"required": ["location"]
		}`),
	}

	s.AddTool(tool, func(ctx context.Context, request mcp.CallToolRequest) (*mcp.CallToolResult, error) {
		args := request.GetArguments()
		location, _ := args["location"].(string)
		cuisine, _ := args["cuisine"].(string)
		placeType, _ := args["place_type"].(string)
		radius, limit := 0, 0
		if r, ok := args["radius"].(float64); ok {
			radius = int(r)
		}
		if l, ok := args["limit"].(float64); ok {
			limit = int(l)
		}

		places, err := client.SearchRestaurants(ctx, location, cuisine, placeType, radius, limit)
		if err != nil {
			return mcp.NewToolResultError(fmt.Sprintf("Search failed: %v", err)), nil
		}
		structured := SearchResults{Restaurants: []Restaurant{}, Source: "openstreetmap", Attribution: osmAttribution}
		for _, p := range places {
			structured.Restaurants = append(structured.Restaurants, RestaurantFromOSM(p))
		}
		return toolResult(FormatOSMPlaces(places), structured), nil
	})
}
