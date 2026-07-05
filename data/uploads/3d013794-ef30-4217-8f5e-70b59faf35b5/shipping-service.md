# Shipping Service

The Shipping Service accepts fulfilment requests for confirmed Sock Shop
orders. Rather than shipping synchronously, it places each shipment task onto a
**RabbitMQ** queue so that fulfilment can be processed asynchronously by the
Queue Master worker. It is a **Spring Boot** (Java) service.

## Responsibilities

- Accept a shipment request for a confirmed order.
- Publish the shipment task to the RabbitMQ shipping queue.
- Return a shipment reference to the Orders Service immediately.

## Dependencies

- **RabbitMQ** — message broker that buffers shipment tasks.
- **Queue Master** — worker that consumes and processes the shipment tasks.

## Consumers

- **Orders Service** requests shipment after payment has been authorized.

## Tech stack

- Java
- Spring Boot
- RabbitMQ
