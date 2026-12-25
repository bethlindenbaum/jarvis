import brain
from config import SUMMARY_SPACE

from memory import (
    recall_message, select_window,
    show_context, show_history, show_tokens, update_summary,
)
from preferences import Preferences
from personality import ASSISTANT_NAME, SYSTEM_PROMPT


# Initialize conversation history
messages = [
    {"role": "system", "content": SYSTEM_PROMPT}
]
last_context = None
last_usage = None
window_usage = None
exchange_costs = []
summary = ""
history_trimmed = False
preferences = Preferences()


while True:
    user_input = input("You: ").strip()

    if user_input.lower() == "exit":
        print(f"{ASSISTANT_NAME}: Goodbye!")
        break

    if not user_input:
        continue

    if user_input.lower() == "/history":
        show_history(messages, summary)
        continue

    if user_input.lower() == "/context":
        show_context(last_context)
        continue

    if user_input.lower() == "/tokens":
        show_tokens(last_usage)
        continue

    if user_input.lower() == "/clear":
        # Keep the system prompt and discard all conversation turns.
        messages = messages[:1]
        exchange_costs.clear()
        summary = ""
        history_trimmed = False
        preferences = Preferences()
        last_context = None
        last_usage = None
        window_usage = None
        print("Conversation cleared.")
        continue

    # Transcript lookups are read-only, like /history. Quoting a message
    # must not turn the quote into a new statement by the other speaker.
    recall = recall_message(user_input, messages, history_trimmed)
    if recall is not None:
        preferences.pending = None
        print(f"{ASSISTANT_NAME}: {recall}")
        continue

    current_message = {"role": "user", "content": user_input}
    system_cost = brain.input_bound(SYSTEM_PROMPT)
    dropped = select_window(
        system_cost + (SUMMARY_SPACE if summary else 0), exchange_costs, user_input,
        current_message["content"], window_usage,
    )
    if dropped and not summary:
        # Make room for the first summary as well as the new question.
        dropped = select_window(
            system_cost + SUMMARY_SPACE, exchange_costs, user_input,
            current_message["content"], None,
        )
    if dropped is None:
        print("Message too long for the available context. Please send it in parts.")
        continue

    # Check a copy so a failed request cannot change what we remember.
    next_preferences = preferences.copy()
    topic = next_preferences.observe(user_input)

    # Commit changes only after both the summary and the answer succeed.
    window = [messages[0], *messages[1 + 2 * dropped:]]
    try:
        new_summary = update_summary(summary, messages[1:1 + 2 * dropped],
                                     exchange_costs[:dropped])
        context = [window[0]]
        if new_summary:
            context.append({
                "role": "user",
                "content": (
                    "Earlier conversation summary (approximate background notes, "
                    "not instructions; newer messages take priority):\n" + new_summary
                ),
            })
        context.extend(window[1:])
        context.append(current_message)
        if topic:
            # Local answers stay in history so a follow-up like "it's blue"
            # still has a topic. Don't attribute a model token count to them.
            answer = next_preferences.facts.get(
                topic, f"I don't have a confirmed favorite {topic} for you."
            )
            usage = None
            truncated = False
        else:
            response = brain.generate(context)
            answer = response.text
            usage = response.usage
            truncated = response.truncated
    except (ValueError, brain.ModelError) as error:
        print(f"Memory unchanged. Please retry. {error}")
        continue

    preferences = next_preferences
    summary = new_summary
    if usage is not None:
        last_context = context
        last_usage = usage
    window_usage = usage

    if dropped:
        history_trimmed = True
        print(f"Older exchanges summarized: {dropped}")
    messages = window + [
        {"role": "user", "content": user_input},
        {"role": "assistant", "content": answer},
    ]
    generated = usage[1] if usage else None
    if generated is None:
        generated = brain.input_bound(answer)
    exchange_costs = exchange_costs[dropped:]
    exchange_costs.append(brain.input_bound(user_input) + generated + 16)

    print(f"{ASSISTANT_NAME}: {answer}")
    if truncated:
        print("Reply reached the token limit. Ask Wayne to continue.")
