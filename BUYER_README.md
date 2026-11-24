# BlockHost operator deployment notes

This document is an internal operator reference for deploying the BlockHost service. BlockHost is operated as one hosted company and is not sold as a self-hosted Personal or Reseller software kit.

## Local operator stack

The repository's development and operator compose files can start the API, database, and Redis services. Configure secrets and provider integrations through the deployment environment. Do not use local defaults for a public production environment.

## Product integrations

BlockHost is the source of truth for accounts, subscriptions, credit balances, and deployment APIs. Studio and Tiaga authenticate as customers and call BlockHost APIs. The VPS service validates BlockHost identity and settles charges against the BlockHost wallet.

## Production operations

Use the deployment workflows under `deploy/` for the hosted control plane. Keep database backups, provider credentials, payment configuration, customer support terms, and incident procedures under BlockHost operator control. This file is not a customer-facing self-hosting offer or service agreement.
