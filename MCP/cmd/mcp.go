package cmd

import (
	"context"
	"fmt"
	"net/http"
	"os"
	"os/signal"
	"syscall"

	"mcp-google-places/internal"

	"github.com/mark3labs/mcp-go/server"
	"github.com/spf13/cobra"
)

var (
	mcpTransport string
	mcpPort      int
)

var mcpCmd = &cobra.Command{
	Use:   "mcp",
	Short: "Start the MCP server",
	Long:  `Start the Model Context Protocol (MCP) server for Google Places Search`,
	Run: func(cmd *cobra.Command, args []string) {
		// The Google key is optional: without it the server offers only the
		// free OpenStreetMap search.
		if _, err := internal.GetAPIKey(configPath); err != nil {
			fmt.Fprintln(os.Stderr, "No Google API key found, so only the free OpenStreetMap search is available.")
			fmt.Fprintln(os.Stderr, "To add Google Places search, set GOOGLE_API_KEY or use --config with a file containing google_api_key.")
		} else {
			fmt.Fprintln(os.Stderr, "Google API key found: Google Places search is available alongside OpenStreetMap.")
		}

		fmt.Println("Starting MCP Google Places Server...")
		fmt.Printf("Transport: %s\n", mcpTransport)

		mcpServer := internal.MCPServer(configPath)

		switch mcpTransport {
		case "stdio":
			// Stdio transport
			fmt.Println("Server running on stdio...")
			stdioServer := server.NewStdioServer(mcpServer)
			stdioServer.Listen(context.Background(), os.Stdin, os.Stdout)

		case "http", "streamable-http":
			// Streamable HTTP transport
			addr := fmt.Sprintf(":%d", mcpPort)
			fmt.Printf("Server running on http://localhost%s/mcp\n", addr)

			httpServer := server.NewStreamableHTTPServer(mcpServer)

			// Start server with graceful shutdown
			go func() {
				if err := http.ListenAndServe(addr, httpServer); err != nil && err != http.ErrServerClosed {
					fmt.Fprintf(os.Stderr, "HTTP server error: %v\n", err)
					os.Exit(1)
				}
			}()

			// Wait for interrupt signal
			quit := make(chan os.Signal, 1)
			signal.Notify(quit, syscall.SIGINT, syscall.SIGTERM)
			<-quit

			fmt.Println("\nShutting down server...")

		default:
			fmt.Fprintf(os.Stderr, "Unknown transport: %s\n", mcpTransport)
			fmt.Fprintln(os.Stderr, "Available transports: stdio, http, streamable-http")
			os.Exit(1)
		}
	},
}

func init() {
	mcpCmd.Flags().StringVarP(&mcpTransport, "transport", "t", "stdio", "Transport type (stdio, http, streamable-http)")
	mcpCmd.Flags().IntVarP(&mcpPort, "port", "p", 8080, "Port for HTTP/streamable-http transport")
	RootCmd.AddCommand(mcpCmd)
}
