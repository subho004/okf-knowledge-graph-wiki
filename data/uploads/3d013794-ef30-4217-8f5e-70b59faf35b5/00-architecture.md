# Sock Shop Architecture Overview

Sock Shop is a cloud-native reference application that models the user-facing
part of an online store that sells socks. It is intentionally built from many
independent microservices, written in different languages, to demonstrate
microservice and cloud-native patterns such as an API gateway, decomposition
by subdomain, a private database per service, and asynchronous messaging.

## Services

- **Front-end** — Node.js single-page application and API gateway.
- **Catalogue Service** — Go service backed by a MySQL catalogue database.
- **Carts Service** — Spring Boot service backed by a MongoDB carts database.
- **Orders Service** — Spring Boot service that orchestrates checkout.
- **Payment Service** — Go service that authorizes payments.
- **Shipping Service** — Spring Boot service that queues shipments to RabbitMQ.
- **Queue Master** — worker that consumes shipping tasks from RabbitMQ.
- **User Service** — Go service backed by a MongoDB user database.

## Cross-cutting technologies

The platform uses MySQL and MongoDB for persistence and RabbitMQ for
asynchronous messaging between the Orders Service, the Shipping Service, and
the Queue Master worker.
