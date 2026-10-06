# Optional Caddy sites

The production Caddyfile imports everything matching `/etc/caddy/extras/*.caddy`
at startup. This directory ships with no `*.caddy` files — the glob simply
matches nothing, and Caddy starts normally.

To serve an additional site (e.g. Blockhost Studio behind the same Caddy):

```sh
cp studio.caddy.example studio.caddy
# then set in ../.env:
#   STUDIO_DOMAIN=studio.yourdomain.com
#   STUDIO_UPSTREAM=172.17.0.1:8001
# and recreate the proxy:
docker compose -f docker-compose.prod.yml up -d caddy
```

Both `STUDIO_DOMAIN` and `STUDIO_UPSTREAM` must be set in `.env` before
`studio.caddy` exists, otherwise Caddy fails to parse the site and the proxy
container will restart-loop. Files ending in `.example` are never imported.
