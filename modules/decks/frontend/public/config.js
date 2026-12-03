// Deployment-time configuration. This default is empty: the app falls back to
// build-time VITE_DECKS_* values and then to its defaults. The container
// entrypoint (docker/40-decks-config.sh) overwrites this file at startup.
window.__DECKS_CONFIG__ = {};
