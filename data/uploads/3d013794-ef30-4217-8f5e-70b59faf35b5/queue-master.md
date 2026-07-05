# Queue Master

The Queue Master is a background worker that processes shipment tasks for Sock
Shop. It consumes messages from the **RabbitMQ** shipping queue that were
published by the Shipping Service and simulates the work of dispatching each
order. It is a **Spring Boot** (Java) worker with no synchronous API.

## Responsibilities

- Subscribe to the RabbitMQ shipping queue.
- Consume shipment tasks as they arrive.
- Process each shipment and acknowledge the message on completion.

## Dependencies

- **RabbitMQ** — message broker that delivers shipment tasks.
- **Shipping Service** — producer that enqueues the shipment tasks.

## Tech stack

- Java
- Spring Boot
- RabbitMQ
