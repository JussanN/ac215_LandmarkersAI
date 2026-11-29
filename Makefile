run:
	docker compose --profile data-refresh run --rm --build ingestion
	docker compose --profile data-refresh run --rm --build preparation
	docker compose --profile rag-setup run --rm --build rag-index
	docker compose up -d --build
	docker compose run --rm orchestrator python -m services.orchestrator.app

stop:
	docker compose down
