"""Offline feasibility test for a selected text branch. No archive or network access."""


def excerpt(record, leaf, approved, budget=4000):
    """Take only approved text nodes on one branch of an export-like mapping."""
    if not approved or leaf != record["current_node"]:
        raise ValueError("Select the current branch and specific messages")
    rows = []
    seen = set()
    nodes = record["mapping"]
    while leaf is not None:
        if leaf in seen or leaf not in nodes or len(seen) >= 10000:
            raise ValueError("Invalid parent chain")
        seen.add(leaf)
        node = nodes[leaf]
        if leaf in approved:
            msg = node["message"]
            role = msg["author"]["role"]
            content = msg["content"]
            if (role not in ("user", "assistant") or content["content_type"] != "text"
                    or msg.get("metadata", {}).get("is_visually_hidden_from_conversation")
                    or msg.get("recipient", "all") != "all"
                    or not isinstance(content["parts"], list)
                    or not all(isinstance(s, str) for s in content["parts"])):
                raise ValueError("Unsupported message")
            text = "\n".join(content["parts"])
            budget -= len(text)
            if budget < 0:
                raise ValueError("Preview too long")
            rows.append((role, text))
        leaf = node["parent"]
    if not seen.issuperset(approved):
        raise ValueError("Selection outside active branch")
    return rows[::-1]
