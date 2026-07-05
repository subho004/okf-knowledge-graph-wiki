# Carts Service

The Carts Service manages each customer's shopping cart for Sock Shop. It
stores the items a customer intends to purchase and keeps the cart available
across sessions until checkout. It is a **Spring Boot** (Java) service backed
by a dedicated **MongoDB** carts database.

## Responsibilities

- Create and retrieve a customer's cart.
- Add, update, and remove items in the cart.
- Merge an anonymous session cart into a customer cart after login.
- Clear the cart once an order has been successfully placed.

## Dependencies

- **Carts Database** — MongoDB store holding cart documents keyed by customer.

## Consumers

- **Front-end** reads and writes the cart as the customer shops.
- **Orders Service** reads the cart contents when creating an order.

## Tech stack

- Java
- Spring Boot
- MongoDB
