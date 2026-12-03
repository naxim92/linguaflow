#!/bin/sh
# Writes the browser runtime configuration (/config.js) from the container
# environment before nginx starts. Run by the nginx image entrypoint.
#
#   DECKS_WEB_API_BASE_URL       Decks API base URL as the *browser* reaches it,
#                                e.g. http://localhost:8000/api/v1/decks.
#                                Never a Compose DNS name such as http://api:8000.
#   DECKS_DEV_USER_ID            \
#   DECKS_DEV_LEARNING_LANGUAGE   | Replaceable dev learner context (optional;
#   DECKS_DEV_INTERFACE_LOCALE    | the app defaults match the backend's).
#   DECKS_DEV_CEFR_LEVEL         /
set -eu

target=/usr/share/nginx/html/config.js

# JSON string literal: escape backslashes and double quotes; reject control
# characters (including newlines) instead of trying to encode them.
json_string() {
  case "$1" in
    *[[:cntrl:]]*)
      echo "40-decks-config.sh: $2 must not contain control characters" >&2
      exit 1
      ;;
  esac
  printf '"%s"' "$(printf '%s' "$1" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g')"
}

entries=""
add() {
  value=$(eval "printf '%s' \"\${$1:-}\"")
  [ -n "$value" ] || return 0
  entry="$(json_string "$2" key): $(json_string "$value" "$1")"
  entries="${entries:+$entries, }$entry"
}

case "${DECKS_WEB_API_BASE_URL:-}" in
  "" | /* | http://* | https://*) ;;
  *)
    echo "40-decks-config.sh: DECKS_WEB_API_BASE_URL must be an http(s) URL or an absolute path" >&2
    exit 1
    ;;
esac

add DECKS_WEB_API_BASE_URL apiBaseUrl
add DECKS_DEV_USER_ID devUserId
add DECKS_DEV_LEARNING_LANGUAGE devLearningLanguage
add DECKS_DEV_INTERFACE_LOCALE devInterfaceLocale
add DECKS_DEV_CEFR_LEVEL devCefrLevel

printf 'window.__DECKS_CONFIG__ = {%s};\n' "$entries" > "$target"
echo "40-decks-config.sh: API base URL ${DECKS_WEB_API_BASE_URL:-<app default>}"
