# LandmarkersAI UI

A static frontend for the LPC project review workspace. Built with vanilla HTML, CSS, and lightweight JavaScript, it is served via Nginx inside a Docker container.

## Running the UI

### Using Docker Compose

From the root directory of the repository, you can start the UI using the central Compose setup:

```sh
# Build and start the UI container from the repository root
docker compose up --build -d ui
```

## Files

`index.html` contains the page structure and mockup content.
`styles.css` contains the responsive presentation.
`app.js` handles tab navigation, saves edited project details in browser storage, and displays a local-only chatbot placeholder.
`Dockerfile` build and run the static site.

The Overview, Details, Similar Cases, LPC Rules, and Ask Chatbot tabs are implemented as separate HTML sections for scalability down the line. The chatbot does not contact a model or service.
