# Go MCP server: restaurant search tools over MCP (streamable HTTP).
FROM golang:1.25-alpine AS build
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY . .
RUN CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /out/mcp-google-places .

# Distroless: just the binary, CA certificates and a non-root user (no shell).
FROM gcr.io/distroless/static-debian12:nonroot
COPY --from=build /out/mcp-google-places /usr/local/bin/mcp-google-places
EXPOSE 8080
ENTRYPOINT ["mcp-google-places"]
CMD ["mcp", "--transport", "http", "--port", "8080"]
