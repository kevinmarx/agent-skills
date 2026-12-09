#!/usr/bin/env bash
# mystatus: Total Expert GitLab merge request status in one GraphQL call.
# Usage: status.sh
# Output: JSON {username, to_review: [...], needs_action: [...]} or {error}.
# Read-only: it never approves, comments on or merges anything.

set -euo pipefail

GROUP_PREFIX="total-expert/"

read -r -d '' QUERY <<'EOF' || true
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

if ! RAW=$(glab api graphql -f query="$QUERY" 2>&1); then
  jq -n --arg msg "$RAW" '{error: ("glab api graphql failed: " + $msg)}'
  exit 1
fi

echo "$RAW" | jq --arg prefix "$GROUP_PREFIX" '
  if .errors then {error: (.errors | map(.message) | join("; "))} else
  .data.currentUser as $me
  | ($me.username) as $user
  | {
      username: $user,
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
'
