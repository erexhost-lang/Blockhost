# BlockHost hosted platform architecture

**Status:** Technical snapshot of the single hosted product.
**Date:** October 19, 2026

## Product context

BlockHost is operated as a hosted developer cloud company, not as Personal or Reseller software editions. The product joins the BlockHost control plane, worker fleet and VPS capacity, Tiaga CLI, and BlockHost Studio behind one customer identity and billing system.

The backend contains deployment orchestration, managed databases, domains, game-server workflows, subscriptions, credits, usage metering, and provider integrations. These are platform capabilities used by BlockHost to serve its customers.

## Hosted platform behavior

The backend has one `hosted` configuration: public account registration is enabled, there is no build-time node cap, and customer billing and credit APIs are mounted for the platform.

The integration boundaries are:

- BlockHost owns customer identity, subscriptions, credit balance, and deployment APIs.
- Studio and Tiaga authenticate as the customer and call BlockHost APIs.
- BlockHost VPS checks and settles customer credit usage through BlockHost's internal wallet API.

Pricing, provider credentials, and service terms are operator-managed configuration. This document is not a customer price list or service agreement.
