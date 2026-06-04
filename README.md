# DSS E-Sign Portal

Production deployment source for the Diamond State Studios client agreement signer.

This repository intentionally contains only the production signer runtime and deployment configuration. It excludes client work packets, local automation runs, cached bytecode, and private workspace material.

## Production defaults

- Public URL target: https://sign.diamondstatestudios.com
- Health check: /health
- Runtime data: /var/dss-esign
- Dockerfile: Dockerfile.esign
- Admin creation/reissue routes require DSS_ESIGN_ADMIN_TOKEN

Do not send client signing links until the deployed URL passes the pre-send verification workflow.
