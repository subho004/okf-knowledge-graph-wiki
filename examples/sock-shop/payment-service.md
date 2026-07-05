# Payment Service

The Payment Service authorizes payments for Sock Shop. It receives the order
total and the customer's card details from the Orders Service and returns
whether the charge is authorized, applying a simple spending limit in the
reference implementation. It is a small, stateless **Go** service.

## Responsibilities

- Accept an authorization request containing the amount and card details.
- Apply the configured payment authorization rules and spending limit.
- Return an authorization decision with a human-readable message.

## Dependencies

- The Payment Service is stateless and holds no database of its own.

## Consumers

- **Orders Service** calls the Payment Service during checkout to authorize
  the order total before confirming the order.

## Tech stack

- Go
