# NYC LPC AI Agent UI

A minimal, static version of the LPC project review mockup. The page is plain HTML, CSS, and a small amount of JavaScript served by Nginx in a Docker container. It has no backend or API dependencies.

## Run with Docker

From this directory, build the image and start the site:

```sh
docker compose up --build -d
```

Open <http://localhost:8080>. To use a different host port, set `UI_PORT` before running Compose. For example, in PowerShell:

```powershell
$env:UI_PORT = "8081"
docker compose up --build -d
```

Stop the container with:

```sh
docker compose down
```

## Files

- `index.html` contains the page structure and mockup content.
- `styles.css` contains the responsive presentation.
- `app.js` handles tab navigation, saves edited project details in browser storage, and displays a local-only chatbot placeholder.
- `Dockerfile` and `compose.yaml` build and run the static site.

The Overview, Details, Similar Cases, LPC Rules, and Ask Chatbot tabs are implemented as separate HTML sections so they can be moved into React components when frontend development begins. The chatbot does not contact a model or service.
