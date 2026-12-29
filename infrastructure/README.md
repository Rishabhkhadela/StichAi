Use the root compose.yaml and Dockerfile. Setup is in ../docs/LOCAL_DEVELOPMENT_GUIDE.md. The API, worker and dispatcher share one image. Redis and PostgreSQL have no published host ports.

For one private Linux host see ../docs/PRIVATE_LINUX_DEPLOYMENT_CHECKLIST.md. It uses compose.staging.yaml with compose.private.yaml and the folder private.
