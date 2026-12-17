package internal

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"strings"
	"sync"

	"github.com/mark3labs/mcp-go/mcp"
	"github.com/mark3labs/mcp-go/server"
)

// DefaultPlacesBaseURL is the Google Places API (v1) endpoint.
const DefaultPlacesBaseURL = "https://places.googleapis.com/v1"

// placesFieldMask lists the place fields requested from the API.
const placesFieldMask = "places.id,places.displayName,places.formattedAddress,places.rating,places.userRatingCount,places.types,places.priceLevel,places.location,places.googleMapsUri,places.websiteUri,places.nationalPhoneNumber,places.regularOpeningHours.weekdayDescriptions,places.photos"

// GooglePlacesClient handles Google Places API requests
type GooglePlacesClient struct {
	APIKey  string
	BaseURL string
}

// NewGooglePlacesClient creates a new Google Places API client.
// The GOOGLE_PLACES_API_URL environment variable overrides the API base URL,
// which lets tests and local demos point the server at a stand-in API.
func NewGooglePlacesClient(apiKey string) *GooglePlacesClient {
	baseURL := os.Getenv("GOOGLE_PLACES_API_URL")
	if baseURL == "" {
		baseURL = DefaultPlacesBaseURL
	}
	return &GooglePlacesClient{APIKey: apiKey, BaseURL: strings.TrimRight(baseURL, "/")}
}

// DisplayName represents the display name object from the API
type DisplayName struct {
	Text         string `json:"text,omitempty"`
	LanguageCode string `json:"languageCode,omitempty"`
}

// SearchResult represents a place search result from the new Places API
type SearchResult struct {
	ID            string        `json:"id,omitempty"`
	DisplayName   DisplayName   `json:"displayName"`
	Address       string        `json:"formattedAddress,omitempty"`
	Rating        float64       `json:"rating,omitempty"`
	UserRatings   int           `json:"userRatingCount,omitempty"`
	Types         []string      `json:"types,omitempty"`
	PriceLevel    string        `json:"priceLevel,omitempty"`
	Location      *LatLng       `json:"location,omitempty"`
	GoogleMapsURI string        `json:"googleMapsUri,omitempty"`
	WebsiteURI    string        `json:"websiteUri,omitempty"`
	Phone         string        `json:"nationalPhoneNumber,omitempty"`
	OpeningHours  *OpeningHours `json:"regularOpeningHours,omitempty"`
	Photos        []PlacePhoto  `json:"photos,omitempty"`
	// PhotoURI is a short-lived, key-free image URL for the first photo,
	// filled in by ResolvePhotoURIs.
	PhotoURI string `json:"-"`
}

// LatLng is a point on the map.
type LatLng struct {
	Latitude  float64 `json:"latitude"`
	Longitude float64 `json:"longitude"`
}

// OpeningHours holds a place's regular opening hours.
type OpeningHours struct {
	WeekdayDescriptions []string `json:"weekdayDescriptions,omitempty"`
}

// PlacePhoto references one of a place's photos.
type PlacePhoto struct {
	Name string `json:"name"`
}

// PlacesAPIResponse represents the new Places API response
type PlacesAPIResponse struct {
	Places []SearchResult `json:"places,omitempty"`
	Status string         `json:"status,omitempty"`
}

// SearchResponse represents the old API response (for backward compatibility)
type SearchResponse struct {
	Results []SearchResult `json:"results"`
	Status  string         `json:"status"`
}

// placesAPIResponse is the subset of the Places API response this server uses.
type placesAPIResponse struct {
	Places []SearchResult `json:"places"`
}

// post sends a request to a Places API endpoint and decodes the response.
// A non-2xx status is returned as an error so callers never mistake an API
// failure (such as a bad key) for an empty result.
func (c *GooglePlacesClient) post(endpoint string, body []byte) (*placesAPIResponse, error) {
	req, err := http.NewRequest("POST", c.BaseURL+endpoint, bytes.NewReader(body))
	if err != nil {
		return nil, fmt.Errorf("failed to create request: %w", err)
	}

	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("X-Goog-Api-Key", c.APIKey)
	req.Header.Set("X-Goog-FieldMask", placesFieldMask)

	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		return nil, fmt.Errorf("failed to make request: %w", err)
	}
	defer resp.Body.Close()

	respBody, err := io.ReadAll(resp.Body)
	if err != nil {
		return nil, fmt.Errorf("failed to read response: %w", err)
	}

	if resp.StatusCode < 200 || resp.StatusCode > 299 {
		return nil, fmt.Errorf("places API returned HTTP %d: %s", resp.StatusCode, string(respBody[:min(300, len(respBody))]))
	}

	// Check if response is HTML (error page) instead of JSON
	if len(respBody) > 0 && respBody[0] == '<' {
		return nil, fmt.Errorf("API returned HTML error page: %s", string(respBody[:min(200, len(respBody))]))
	}

	var apiResp placesAPIResponse
	if err := json.Unmarshal(respBody, &apiResp); err != nil {
		return nil, fmt.Errorf("failed to parse response: %w - raw response: %s", err, string(respBody[:min(200, len(respBody))]))
	}
	return &apiResp, nil
}

// SearchText searches for places using the new Google Places API (v1)
func (c *GooglePlacesClient) SearchText(query string) ([]SearchResult, error) {
	endpoint := "/places:searchText"

	// Request body
	body := map[string]interface{}{
		"textQuery": query,
	}
	bodyBytes, err := json.Marshal(body)
	if err != nil {
		return nil, fmt.Errorf("failed to marshal request: %w", err)
	}

	apiResp, err := c.post(endpoint, bodyBytes)
	if err != nil {
		return nil, err
	}

	return apiResp.Places, nil
}

// SearchNearby searches for places near a location using the new Google Places API (v1)
func (c *GooglePlacesClient) SearchNearby(location string, radius int, placeType string) ([]SearchResult, error) {
	endpoint := "/places:searchNearby"

	// Parse location
	var lat, lng float64
	_, err := fmt.Sscanf(location, "%f,%f", &lat, &lng)
	if err != nil {
		return nil, fmt.Errorf("invalid location format, expected 'lat,lng': %w", err)
	}

	// Request body
	body := map[string]interface{}{
		"locationRestriction": map[string]interface{}{
			"circle": map[string]interface{}{
				"center": map[string]interface{}{
					"latitude":  lat,
					"longitude": lng,
				},
				"radius": radius,
			},
		},
	}

	if placeType != "" {
		body["includedType"] = placeType
	}

	bodyBytes, err := json.Marshal(body)
	if err != nil {
		return nil, fmt.Errorf("failed to marshal request: %w", err)
	}

	apiResp, err := c.post(endpoint, bodyBytes)
	if err != nil {
		return nil, err
	}

	return apiResp.Places, nil
}

// ResolvePhotoURIs fills in PhotoURI for the first max results that have a
// photo. It asks the Places API for a short-lived image URL that needs no key,
// so the key is never sent to browsers. Failures leave PhotoURI empty.
// Each photo lookup is a billed Places API request.
func (c *GooglePlacesClient) ResolvePhotoURIs(results []SearchResult, max int) {
	var wg sync.WaitGroup
	for i := range results {
		if i >= max || len(results[i].Photos) == 0 {
			continue
		}
		wg.Add(1)
		go func(r *SearchResult) {
			defer wg.Done()
			r.PhotoURI = c.photoURI(r.Photos[0].Name)
		}(&results[i])
	}
	wg.Wait()
}

func (c *GooglePlacesClient) photoURI(photoName string) string {
	req, err := http.NewRequest("GET", c.BaseURL+"/"+photoName+"/media?maxWidthPx=480&skipHttpRedirect=true", nil)
	if err != nil {
		return ""
	}
	req.Header.Set("X-Goog-Api-Key", c.APIKey)
	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		return ""
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return ""
	}
	var body struct {
		PhotoURI string `json:"photoUri"`
	}
	if json.NewDecoder(resp.Body).Decode(&body) != nil {
		return ""
	}
	return body.PhotoURI
}

// min returns the minimum of two integers
func min(a, b int) int {
	if a < b {
		return a
	}
	return b
}

// MCPServer creates and configures the MCP server.
//
// The free OpenStreetMap search tool is always offered. The Google Places
// tool is added only when a Google API key is configured, so the agent never
// sees a tool that can't work.
func MCPServer(configPath string) *server.MCPServer {
	s := server.NewMCPServer(
		"mcp-google-places",
		"1.0.0",
	)

	AddOSMTool(s, NewOSMClient())

	if _, err := GetAPIKey(configPath); err == nil {
		addGooglePlacesTool(s, configPath)
	}

	return s
}

// addGooglePlacesTool registers the Google Places search tool.
func addGooglePlacesTool(s *server.MCPServer, configPath string) {

	// Define input schema as raw JSON
	inputSchema := json.RawMessage(`{
		"type": "object",
		"properties": {
			"query": {
				"type": "string",
				"description": "Text search query (e.g., 'Italian restaurant in New York')"
			},
			"location": {
				"type": "string",
				"description": "Location for nearby search in format 'latitude,longitude' (e.g., '40.7128,-74.0060')"
			},
			"radius": {
				"type": "integer",
				"description": "Radius for nearby search in meters (default: 1000)",
				"default": 1000
			},
			"place_type": {
				"type": "string",
				"description": "Type of place to search for (e.g., 'restaurant', 'cafe', 'hospital')",
				"default": "restaurant"
			}
		},
		"required": ["query"]
	}`)

	// Add Google Places Search tool
	tool := mcp.Tool{
		Name: "google_places_search",
		Description: `Search for places using Google Places API.
You can search by:
- Text query (e.g., "restaurants in San Francisco")
- Nearby search with location coordinates

Returns place details including name, address, rating, and location.`,
		RawInputSchema: inputSchema,
	}

	s.AddTool(tool, func(ctx context.Context, request mcp.CallToolRequest) (*mcp.CallToolResult, error) {
		// Try to get API key from config first, then fall back to environment variable
		apiKey, apiErr := GetAPIKey(configPath)
		if apiErr != nil {
			return &mcp.CallToolResult{
				Content: []mcp.Content{
					mcp.NewTextContent(fmt.Sprintf("Error: %v\n\nTo resolve:\n  1. Set GOOGLE_API_KEY environment variable\n  2. Or create a config file at ~/.mcp-google-places/config.yaml", apiErr)),
				},
			}, nil
		}

		client := NewGooglePlacesClient(apiKey)

		args := request.GetArguments()
		query, _ := args["query"].(string)
		location, _ := args["location"].(string)
		radius := 1000
		placeType := "restaurant"

		if r, ok := args["radius"].(float64); ok {
			radius = int(r)
		}
		if pt, ok := args["place_type"].(string); ok {
			placeType = pt
		}

		var results []SearchResult
		var searchErr error

		// Use nearby search if location is provided, otherwise use text search
		if location != "" {
			results, searchErr = client.SearchNearby(location, radius, placeType)
		} else {
			results, searchErr = client.SearchText(query)
		}

		if searchErr != nil {
			return mcp.NewToolResultError(fmt.Sprintf("Search failed: %v", searchErr)), nil
		}

		client.ResolvePhotoURIs(results, 6)
		structured := SearchResults{Restaurants: []Restaurant{}, Source: "google"}
		for _, r := range results {
			structured.Restaurants = append(structured.Restaurants, RestaurantFromGoogle(r))
		}

		if len(results) == 0 {
			return toolResult("No results found", structured), nil
		}
		return toolResult(FormatGoogleResults(results), structured), nil
	})
}
