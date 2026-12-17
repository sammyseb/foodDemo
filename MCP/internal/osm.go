package internal

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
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
// A place name is turned into coordinates with Nominatim, then restaurants
// near those coordinates are found with the Overpass API. Both are public
// services run by volunteers, with usage policies to respect:
//   - Nominatim: at most 1 request per second, and a User-Agent that
//     identifies the application (https://operations.osmfoundation.org/policies/nominatim/).
//   - Overpass: modest, non-bulk use.
// Results must credit "© OpenStreetMap contributors" (ODbL licence).

const (
	DefaultNominatimURL = "https://nominatim.openstreetmap.org"
	DefaultOverpassURL  = "https://overpass-api.de/api/interpreter"
	DefaultOSMUserAgent = "restaurant-mcp-demo/1.0"

	osmAttribution   = "Data © OpenStreetMap contributors (openstreetmap.org/copyright)"
	osmDefaultRadius = 2000
	osmMaxRadius     = 10000
	osmDefaultLimit  = 10
	osmMaxLimit      = 25
)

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

// OSMClient searches OpenStreetMap via Nominatim and Overpass.
type OSMClient struct {
	NominatimURL string
	OverpassURL  string
	UserAgent    string
	HTTPClient   *http.Client

	mu            sync.Mutex
	lastNominatim time.Time
	geocodeCache  map[string][2]float64
}

// NewOSMClient creates a client. OSM_NOMINATIM_URL, OSM_OVERPASS_URL and
// OSM_USER_AGENT override the defaults. For anything beyond light use, set
// OSM_USER_AGENT to include contact details, as Nominatim's policy asks.
func NewOSMClient() *OSMClient {
	return &OSMClient{
		NominatimURL: strings.TrimRight(envOr("OSM_NOMINATIM_URL", DefaultNominatimURL), "/"),
		OverpassURL:  envOr("OSM_OVERPASS_URL", DefaultOverpassURL),
		UserAgent:    envOr("OSM_USER_AGENT", DefaultOSMUserAgent),
		HTTPClient:   &http.Client{Timeout: 30 * time.Second},
		geocodeCache: map[string][2]float64{},
	}
}

func envOr(name, fallback string) string {
	if v := os.Getenv(name); v != "" {
		return v
	}
	return fallback
}

var latLngPattern = regexp.MustCompile(`^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$`)

// Geocode returns the coordinates of a place name, or parses "lat,lng".
func (c *OSMClient) Geocode(ctx context.Context, location string) (lat, lon float64, err error) {
	if m := latLngPattern.FindStringSubmatch(location); m != nil {
		lat, _ = strconv.ParseFloat(m[1], 64)
		lon, _ = strconv.ParseFloat(m[2], 64)
		return lat, lon, nil
	}

	key := strings.ToLower(strings.TrimSpace(location))
	if key == "" {
		return 0, 0, fmt.Errorf("location is required")
	}

	c.mu.Lock()
	if coords, ok := c.geocodeCache[key]; ok {
		c.mu.Unlock()
		return coords[0], coords[1], nil
	}
	// Respect Nominatim's limit of one request per second.
	if wait := time.Second - time.Since(c.lastNominatim); wait > 0 {
		time.Sleep(wait)
	}
	c.lastNominatim = time.Now()
	c.mu.Unlock()

	q := url.Values{"q": {location}, "format": {"jsonv2"}, "limit": {"1"}}
	body, err := c.get(ctx, c.NominatimURL+"/search?"+q.Encode())
	if err != nil {
		return 0, 0, fmt.Errorf("geocoding %q: %w", location, err)
	}

	var results []struct {
		Lat string `json:"lat"`
		Lon string `json:"lon"`
	}
	if err := json.Unmarshal(body, &results); err != nil {
		return 0, 0, fmt.Errorf("geocoding %q: bad response: %w", location, err)
	}
	if len(results) == 0 {
		return 0, 0, fmt.Errorf("could not find a place called %q", location)
	}
	lat, err1 := strconv.ParseFloat(results[0].Lat, 64)
	lon, err2 := strconv.ParseFloat(results[0].Lon, 64)
	if err1 != nil || err2 != nil {
		return 0, 0, fmt.Errorf("geocoding %q: bad coordinates in response", location)
	}

	c.mu.Lock()
	c.geocodeCache[key] = [2]float64{lat, lon}
	c.mu.Unlock()
	return lat, lon, nil
}

var cuisinePattern = regexp.MustCompile(`[^a-z0-9_ ]`)

// BuildOverpassQuery builds the Overpass QL query for eating places with a
// name within radius metres of (lat, lon), optionally filtered by cuisine.
func BuildOverpassQuery(lat, lon float64, radius int, cuisine, placeType string, limit int) string {
	filter := ""
	// OSM cuisine tags are lowercase words, e.g. "italian" or "italian;pizza".
	if c := strings.TrimSpace(cuisinePattern.ReplaceAllString(strings.ToLower(cuisine), "")); c != "" {
		filter = fmt.Sprintf(`["cuisine"~"%s",i]`, strings.ReplaceAll(c, " ", "_"))
	}
	amenity := "restaurant"
	switch placeType {
	case "cafe", "fast_food", "bar", "pub", "food_court", "ice_cream":
		amenity = placeType
	}
	around := fmt.Sprintf("(around:%d,%f,%f)", radius, lat, lon)
	return fmt.Sprintf(
		`[out:json][timeout:25];(node["amenity"="%[1]s"]["name"]%[2]s%[3]s;way["amenity"="%[1]s"]["name"]%[2]s%[3]s;);out center %[4]d;`,
		amenity, filter, around, limit,
	)
}

// SearchRestaurants finds eating places near a location.
func (c *OSMClient) SearchRestaurants(ctx context.Context, location, cuisine, placeType string, radius, limit int) ([]OSMPlace, error) {
	if radius <= 0 {
		radius = osmDefaultRadius
	}
	if radius > osmMaxRadius {
		radius = osmMaxRadius
	}
	if limit <= 0 {
		limit = osmDefaultLimit
	}
	if limit > osmMaxLimit {
		limit = osmMaxLimit
	}

	lat, lon, err := c.Geocode(ctx, location)
	if err != nil {
		return nil, err
	}

	query := BuildOverpassQuery(lat, lon, radius, cuisine, placeType, limit)
	body, err := c.post(ctx, c.OverpassURL, url.Values{"data": {query}})
	if err != nil {
		return nil, fmt.Errorf("searching OpenStreetMap: %w", err)
	}

	var resp struct {
		Elements []struct {
			Type   string                      `json:"type"`
			ID     int64                       `json:"id"`
			Lat    float64                     `json:"lat"`
			Lon    float64                     `json:"lon"`
			Center *struct{ Lat, Lon float64 } `json:"center"`
			Tags   map[string]string           `json:"tags"`
		} `json:"elements"`
	}
	if err := json.Unmarshal(body, &resp); err != nil {
		return nil, fmt.Errorf("searching OpenStreetMap: bad response: %w", err)
	}

	places := make([]OSMPlace, 0, len(resp.Elements))
	for _, e := range resp.Elements {
		t := e.Tags
		p := OSMPlace{
			Name:         t["name"],
			Address:      formatOSMAddress(t),
			Cuisine:      strings.ReplaceAll(t["cuisine"], ";", ", "),
			OpeningHours: t["opening_hours"],
			Website:      firstNonEmpty(t["website"], t["contact:website"]),
			Phone:        firstNonEmpty(t["phone"], t["contact:phone"]),
			Lat:          e.Lat,
			Lon:          e.Lon,
			OSMURL:       fmt.Sprintf("https://www.openstreetmap.org/%s/%d", e.Type, e.ID),
		}
		if e.Center != nil {
			p.Lat, p.Lon = e.Center.Lat, e.Center.Lon
		}
		if p.Name != "" {
			places = append(places, p)
		}
	}
	return places, nil
}

func formatOSMAddress(t map[string]string) string {
	street := strings.TrimSpace(t["addr:housenumber"] + " " + t["addr:street"])
	parts := []string{}
	for _, p := range []string{street, t["addr:city"], t["addr:postcode"]} {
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

func (c *OSMClient) get(ctx context.Context, u string) ([]byte, error) {
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, u, nil)
	if err != nil {
		return nil, err
	}
	return c.do(req)
}

func (c *OSMClient) post(ctx context.Context, u string, form url.Values) ([]byte, error) {
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, u, strings.NewReader(form.Encode()))
	if err != nil {
		return nil, err
	}
	req.Header.Set("Content-Type", "application/x-www-form-urlencoded")
	return c.do(req)
}

func (c *OSMClient) do(req *http.Request) ([]byte, error) {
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
	return body, nil
}

// FormatOSMPlaces renders search results as text for the model.
func FormatOSMPlaces(places []OSMPlace) string {
	if len(places) == 0 {
		return "No results found in OpenStreetMap. Try a larger radius, a nearby city, or no cuisine filter.\n\n" + osmAttribution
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
				"radius": {"type": "integer", "description": "Search radius in metres (default 2000, max 10000)"},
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
		return mcp.NewToolResultText(FormatOSMPlaces(places)), nil
	})
}
