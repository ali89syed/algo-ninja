"""Ask the Market Research Agent for a live report (uses OpenAI and Tavily).

uv run python scripts/check_market_research.py
"""

import time

from algoninja.agents.market_research import build_market_research_agent


def main() -> None:
    # 1. Record the start time.
    start = time.perf_counter()

    # 2. Build the research agent.
    agent = build_market_research_agent()

    # 3. Print confirmation that the agent initialized.
    print("PASS: Agent initialized\n")

    # 4. Create a research question.
    question = """
    Investigate NVDA over the past seven days.

    Research:
    - Recent company news and announcements.
    - Positive and negative catalysts.
    - Semiconductor industry developments.
    - Upcoming market-moving events.

    Delegate research to the market-researcher.
    Provide an evidence-based report with source URLs
    and publication dates.
    """

    # 5. Invoke the agent using await agent.ainvoke().
    result = agent.invoke({
        "messages": [
            {"role": "user", "content": question}
        ]
    })

    # 6. Iterate through result["messages"].
    #    Use message.pretty_print().
    print("Result:")
    for message in result["messages"]:
        message.pretty_print()

    # 7. Calculate and print the total execution time.
    elapsed = time.perf_counter() - start
    print(f"\nTotal execution time: {elapsed:.2f} seconds")


if __name__ == "__main__":
    main()
