# User Service

The User Service owns customer identity for Sock Shop. It manages customer
registration and login, and stores the addresses and payment cards associated
with each customer so that checkout can retrieve them. It is written in **Go**
and is backed by a dedicated **MongoDB** user database.

## Responsibilities

- Register new customers and authenticate returning ones.
- Store and return a customer's saved addresses.
- Store and return a customer's saved payment cards.
- Expose customer details to other services during checkout.

## Dependencies

- **User Database** — MongoDB store of customers, addresses, and cards.

## Consumers

- **Front-end** handles registration and login through the User Service.
- **Orders Service** reads the customer address and card during checkout.

## Tech stack

- Go
- MongoDB
