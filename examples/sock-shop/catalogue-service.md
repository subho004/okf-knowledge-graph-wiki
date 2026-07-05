# Catalogue Service

The Catalogue Service owns the product catalogue for Sock Shop. It exposes the
list of socks available for sale, the details and pricing of each sock, and the
set of tags used to filter and browse products. It is written in **Go** and
reads from a dedicated **MySQL** catalogue database.

## Responsibilities

- Serve the paginated list of socks with images, descriptions, and prices.
- Return the details of a single sock by its identifier.
- Provide the list of tags and filter products by one or more tags.
- Report stock counts so the Front-end can show availability.

## Dependencies

- **Catalogue Database** — MySQL store holding the `sock`, `tag`, and
  `sock_tag` tables.

## Consumers

- **Front-end** calls the Catalogue Service to render product listings.
- **Orders Service** reads catalogue prices when building an order.

## Tech stack

- Go
- MySQL
