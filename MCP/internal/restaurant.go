package internal

import (
	"fmt"
	"strings"

	"github.com/mark3labs/mcp-go/mcp"
)

// Restaurant is the structured form of one search result, shared by every
// search tool. Tools return a list of these as MCP structured content
// ({"restaurants": [...], "source": ..., "attribution": ...}) next to a text
// version for the model, so apps can show cards without parsing text.
type Restaurant struct {
	ID           string   `json:"id"`
	Name         string   `json:"name"`
	Address      string   `json:"address,omitempty"`
	Lat          float64  `json:"lat,omitempty"`
	Lon          float64  `json:"lon,omitempty"`
	Cuisine      []string `json:"cuisine,omitempty"`
	OpeningHours []string `json:"opening_hours,omitempty"`
	Website      string   `json:"website,omitempty"`
	Phone        string   `json:"phone,omitempty"`
	MapURL       string   `json:"map_url,omitempty"`
	// Only Google provides these.
	Rating      float64 `json:"rating,omitempty"`
	ReviewCount int     `json:"review_count,omitempty"`
	PriceLevel  int     `json:"price_level,omitempty"` // 1 ($) to 4 ($$$$)
	PhotoURL    string  `json:"photo_url,omitempty"`
	Source      string  `json:"source"` // "openstreetmap" or "google"
}

// SearchResults is a tool's structured content.
type SearchResults struct {
	Restaurants []Restaurant `json:"restaurants"`
	Source      string       `json:"source"`
	Attribution string       `json:"attribution,omitempty"`
}

// toolResult returns text for the model plus the same results as structured content.
func toolResult(text string, results SearchResults) *mcp.CallToolResult {
	return &mcp.CallToolResult{
		Content:           []mcp.Content{mcp.NewTextContent(text)},
		StructuredContent: results,
	}
}

// RestaurantFromOSM converts an OpenStreetMap result.
func RestaurantFromOSM(p OSMPlace) Restaurant {
	r := Restaurant{
		ID:      "osm:" + strings.TrimPrefix(p.OSMURL, "https://www.openstreetmap.org/"),
		Name:    p.Name,
		Address: p.Address,
		Lat:     p.Lat,
		Lon:     p.Lon,
		Website: p.Website,
		Phone:   p.Phone,
		MapURL:  p.OSMURL,
		Source:  "openstreetmap",
	}
	for _, c := range strings.Split(p.Cuisine, ",") {
		if c = strings.TrimSpace(c); c != "" {
			r.Cuisine = append(r.Cuisine, c)
		}
	}
	if p.OpeningHours != "" {
		r.OpeningHours = strings.Split(p.OpeningHours, "; ")
	}
	return r
}

// googlePriceLevels maps the Places API price enum to 1-4.
var googlePriceLevels = map[string]int{
	"PRICE_LEVEL_INEXPENSIVE":    1,
	"PRICE_LEVEL_MODERATE":       2,
	"PRICE_LEVEL_EXPENSIVE":      3,
	"PRICE_LEVEL_VERY_EXPENSIVE": 4,
}

// RestaurantFromGoogle converts a Google Places result.
func RestaurantFromGoogle(s SearchResult) Restaurant {
	r := Restaurant{
		ID:          "google:" + s.ID,
		Name:        s.DisplayName.Text,
		Address:     s.Address,
		Website:     s.WebsiteURI,
		Phone:       s.Phone,
		MapURL:      s.GoogleMapsURI,
		Rating:      s.Rating,
		ReviewCount: s.UserRatings,
		PriceLevel:  googlePriceLevels[s.PriceLevel],
		PhotoURL:    s.PhotoURI,
		Source:      "google",
	}
	if s.Location != nil {
		r.Lat, r.Lon = s.Location.Latitude, s.Location.Longitude
	}
	if s.OpeningHours != nil {
		r.OpeningHours = s.OpeningHours.WeekdayDescriptions
	}
	for _, t := range s.Types {
		// Google types such as "italian_restaurant" name the cuisine.
		if c, ok := strings.CutSuffix(t, "_restaurant"); ok {
			r.Cuisine = append(r.Cuisine, strings.ReplaceAll(c, "_", " "))
		}
	}
	return r
}

// FormatGoogleResults renders Google results as text for the model.
func FormatGoogleResults(results []SearchResult) string {
	var b strings.Builder
	fmt.Fprintf(&b, "Found %d results:\n\n", len(results))
	for _, r := range results {
		fmt.Fprintf(&b, "Name: %s\n", r.DisplayName.Text)
		fmt.Fprintf(&b, "   Address: %s\n", r.Address)
		if r.Rating > 0 {
			fmt.Fprintf(&b, "   Rating: %.1f (%d reviews)\n", r.Rating, r.UserRatings)
		}
		if lvl := googlePriceLevels[r.PriceLevel]; lvl > 0 {
			fmt.Fprintf(&b, "   Price: %s\n", strings.Repeat("$", lvl))
		}
		if r.WebsiteURI != "" {
			fmt.Fprintf(&b, "   Website: %s\n", r.WebsiteURI)
		}
		if r.Phone != "" {
			fmt.Fprintf(&b, "   Phone: %s\n", r.Phone)
		}
		if r.GoogleMapsURI != "" {
			fmt.Fprintf(&b, "   Map: %s\n", r.GoogleMapsURI)
		}
		b.WriteString("\n")
	}
	return b.String()
}
