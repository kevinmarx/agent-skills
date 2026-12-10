#!/usr/bin/env bash
# mystatus: Total Expert morning dashboard, rendered as final markdown.
# Usage: status.sh
# Output: the finished dashboard. Print it verbatim; no further formatting needed.
# Read-only: it never transitions, comments on, approves or merges anything.
#
# Data sources, fetched in parallel:
#   - Jira REST API (search only), with JIRA_EMAIL and JIRA_API_TOKEN from the
#     environment or ~/.secrets
#   - GitLab GraphQL through one `glab api graphql` query
# A failing source shows an error in its own sections; the rest still render.

set -euo pipefail

JIRA_SITE="${JIRA_SITE:-totalexpert.atlassian.net}"
TEAM_PROJECTS="CAMP, COMM"
# PORT is company-wide epics, so pull children of these epics instead of the project.
PORTFOLIO_EPICS="PORT-387, PORT-397, PORT-479"
TEAM_LIMIT=10
MINE_LIMIT=50
GROUP_PREFIX="total-expert/"
SECRETS_FILE="${MYSTATUS_SECRETS_FILE:-$HOME/.secrets}"

MINE_JQL="assignee = currentUser() AND statusCategory != Done ORDER BY priority DESC, updated DESC"
TEAM_JQL="(project in (${TEAM_PROJECTS}) OR parent in (${PORTFOLIO_EPICS})) AND assignee is EMPTY AND statusCategory = \"To Do\" ORDER BY priority DESC, created DESC"

read -r -d '' GITLAB_QUERY <<'EOF' || true
query {
  currentUser {
    username
    authoredMergeRequests(state: opened, first: 100) {
      nodes {
        reference(full: true)
        title
        webUrl
        draft
        conflicts
        detailedMergeStatus
        headPipeline { status }
        discussions(first: 100) { nodes { resolvable resolved } }
        reviewers { nodes { username mergeRequestInteraction { reviewState } } }
      }
    }
    reviewRequestedMergeRequests(state: opened, first: 100) {
      nodes {
        reference(full: true)
        title
        webUrl
        draft
        author { username }
        reviewers { nodes { username mergeRequestInteraction { reviewState } } }
      }
    }
  }
}
EOF

read -r -d '' GITLAB_FILTER <<'EOF' || true
if .errors then {error: (.errors | map(.message) | join("; "))} else
.data.currentUser as $me
| ($me.username) as $user
| {
    to_review: [
      $me.reviewRequestedMergeRequests.nodes[]
      | select(.reference | startswith($prefix))
      | select(.draft | not)
      | select(.author.username != $user)
      | ([.reviewers.nodes[] | select(.username == $user)
          | .mergeRequestInteraction.reviewState][0] // "UNREVIEWED") as $state
      | select($state != "APPROVED" and $state != "REQUESTED_CHANGES")
      | {ref: .reference, title, url: .webUrl, author: .author.username, my_state: $state}
    ],
    needs_action: [
      $me.authoredMergeRequests.nodes[]
      | select(.reference | startswith($prefix))
      | ([.discussions.nodes[] | select(.resolvable and (.resolved | not))] | length) as $unresolved
      | ([.reviewers.nodes[] | select(.mergeRequestInteraction.reviewState == "REQUESTED_CHANGES")
          | .username]) as $blockers
      | (.headPipeline.status // "NONE") as $pipeline
      | {
          ref: .reference, title, url: .webUrl, draft,
          reasons: (
            (if $pipeline == "FAILED" then ["Pipeline failed"] else [] end)
            + (if ($blockers | length) > 0 then ["Changes requested by " + ($blockers | join(", "))] else [] end)
            + (if (.draft | not) and $unresolved > 0 then ["\($unresolved) unresolved thread(s)"] else [] end)
            + (if .conflicts then ["Merge conflicts"] else [] end)
            + (if (.draft | not) and .detailedMergeStatus == "MERGEABLE" then ["Ready to merge"] else [] end)
          )
        }
      | select(.reasons | length > 0)
    ]
  }
end
EOF

read -r -d '' JIRA_FILTER <<'EOF' || true
if (.issues | type) != "array" then
  {error: ((.errorMessages // []) | join("; ") | if . == "" then "unexpected Jira response" else . end)}
else
  {
    items: [.issues[] | {
      key,
      url: ("https://" + $site + "/browse/" + .key),
      status: (.fields.status.name // "?"),
      summary: (.fields.summary // ""),
      priority: (.fields.priority.name // "None")
    }],
    more: ((.nextPageToken != null) or (.isLast == false))
  }
end
EOF

read -r -d '' RENDER <<'EOF' || true
def short_ref:
  (split("!")) as $parts
  | ($parts[0] | split("/")
      | if .[0] == "total-expert" then .[1:] else . end
      | map(select(. != "developers" and . != "domain-services"))
      | join("/")) + "!" + ($parts[1:] | join("!"));

def section($title; $items; line):
  if $items.error then
    "### \($title) (?)\n\($items.error)\n"
  else
    "### \($title) (\($items.list | length))\n"
    + (if ($items.list | length) == 0 then "Nothing here"
       else [$items.list[] | line] | join("\n") end)
    + (if $items.more then "\n_(showing \($items.list | length), more exist)_" else "" end)
    + "\n"
  end;

def jira_line: "- [\(.key)](\(.url)) [\(.status)] \(.summary) — \(.priority)";
def review_line:
  "- [\(.ref | short_ref)](\(.url)) — \"\(.title)\" by @\(.author)"
  + (if .my_state == "REVIEWED" then " (reviewed, awaiting re-review)" else "" end);
def action_line:
  "- [\(.ref | short_ref)](\(.url)) — \"\(.title)\" — "
  + (if .draft then "Draft · " else "" end) + (.reasons | join(" | "));

def jira_section($data; $hint):
  if $data.error then {error: ("Jira error: " + $data.error + $hint)}
  else {list: $data.items, more: $data.more} end;
def gitlab_section($data; $key; $hint):
  if $data.error then {error: ("GitLab error: " + $data.error + $hint)}
  else {list: $data[$key], more: false} end;

($mine[0]) as $m | ($team[0]) as $t | ($gl[0]) as $g
| " (set JIRA_EMAIL and JIRA_API_TOKEN in ~/.secrets)" as $jira_hint
| " (try `! glab auth login`)" as $gl_hint
| [
    "## Morning Status — Total Expert\n",
    section("My Jira Tickets"; jira_section($m; $jira_hint); jira_line),
    section("Unassigned Team Tickets"; jira_section($t; $jira_hint); jira_line),
    section("MRs Needing My Review"; gitlab_section($g; "to_review"; $gl_hint); review_line),
    section("My MRs Needing Action"; gitlab_section($g; "needs_action"; $gl_hint); action_line)
  ]
| join("\n")
EOF

load_jira_credentials() {
  if [[ -n "${JIRA_EMAIL:-}" && -n "${JIRA_API_TOKEN:-}" ]] || [[ ! -f "$SECRETS_FILE" ]]; then
    return 0
  fi
  set +u
  # shellcheck source=/dev/null
  source "$SECRETS_FILE"
  set -u
}

write_error() {
  jq -n --arg msg "$1" '{error: $msg}' > "$2"
}

jira_search() {
  local jql="$1" limit="$2" out="$3"
  if [[ -z "${JIRA_EMAIL:-}" || -z "${JIRA_API_TOKEN:-}" ]]; then
    write_error "JIRA_EMAIL or JIRA_API_TOKEN is not set" "$out"
    return 0
  fi
  local body response status
  body=$(jq -n --arg jql "$jql" --argjson max "$limit" \
    '{jql: $jql, maxResults: $max, fields: ["summary", "status", "priority"]}')
  # POST is the search endpoint's read-only form. Credentials go through stdin
  # config so the token never shows up in the process list.
  if ! response=$(printf 'user = "%s:%s"\n' "$JIRA_EMAIL" "$JIRA_API_TOKEN" \
      | curl -sS -K - -X POST "https://${JIRA_SITE}/rest/api/3/search/jql" \
          -H 'Accept: application/json' -H 'Content-Type: application/json' \
          --data "$body" -D "$out.headers" -w '\n%{http_code}' 2>&1); then
    write_error "request failed: ${response}" "$out"
    return 0
  fi
  status="${response##*$'\n'}"
  response="${response%$'\n'*}"
  if [[ "$status" != "200" ]]; then
    local detail
    detail=$(jq -r '(.errorMessages // []) | join("; ")' <<<"$response" 2>/dev/null || true)
    write_error "HTTP ${status}${detail:+: $detail}" "$out"
    return 0
  fi
  # Bad credentials still get HTTP 200 as an anonymous user with zero issues.
  # Only an authenticated response carries an account id header.
  if ! grep -qi '^x-aaccountid:' "$out.headers"; then
    write_error "authentication failed (anonymous response)" "$out"
    return 0
  fi
  jq --arg site "$JIRA_SITE" "$JIRA_FILTER" <<<"$response" > "$out" \
    || write_error "could not parse Jira response" "$out"
}

gitlab_fetch() {
  local out="$1" raw
  if ! raw=$(glab api graphql -f query="$GITLAB_QUERY" 2>&1); then
    write_error "glab api graphql failed: ${raw}" "$out"
    return 0
  fi
  jq --arg prefix "$GROUP_PREFIX" "$GITLAB_FILTER" <<<"$raw" > "$out" \
    || write_error "could not parse GitLab response" "$out"
}

main() {
  TMP_DIR=$(mktemp -d)
  trap 'rm -rf "$TMP_DIR"' EXIT
  local tmp="$TMP_DIR"

  load_jira_credentials
  jira_search "$MINE_JQL" "$MINE_LIMIT" "$tmp/mine.json" &
  jira_search "$TEAM_JQL" "$TEAM_LIMIT" "$tmp/team.json" &
  gitlab_fetch "$tmp/gitlab.json" &
  wait

  jq -n -r \
    --slurpfile mine "$tmp/mine.json" \
    --slurpfile team "$tmp/team.json" \
    --slurpfile gl "$tmp/gitlab.json" \
    "$RENDER"
}

main "$@"
