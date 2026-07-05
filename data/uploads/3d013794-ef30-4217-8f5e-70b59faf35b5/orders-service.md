# Orders Service

The Orders Service orchestrates checkout for Sock Shop. When a customer places
an order it gathers the customer's address and card from the User Service, the
current basket from the Carts Service, authorizes the charge through the
Payment Service, and then requests fulfilment from the Shipping Service. It is
a **Spring Boot** (Java) service backed by a dedicated **MongoDB** orders
database.

## Responsibilities

- Assemble a new order from the customer's cart, address, and payment card.
- Authorize the total amount before confirming the order.
- Persist the confirmed order and expose order history to the customer.
- Trigger shipment once payment has been authorized.

## Dependencies

- **Carts Service** — supplies the items being ordered.
- **User Service** — supplies the customer's address and card details.
- **Payment Service** — authorizes the order total.
- **Shipping Service** — fulfils the confirmed order.
- **Orders Database** — MongoDB store of confirmed orders.

## Tech stack

- Java
- Spring Boot
- MongoDB
- RabbitMQ
