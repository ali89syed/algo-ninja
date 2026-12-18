import asyncio

from algoninja.agents.trading_strategy import build_agent


async def main() -> None:

    # 1. Build the agent.
    agent = await build_agent()
    print("PASS: Agent initialized")

    # 2. Create a user request.
    question = """
                Analyze AAPL, MSFT, NVDA, SPY and QQQ
                using the EMA 20/50 momentum strategy.

                Identify any fresh BUY signals.

                Compare the candidates and explain your findings
                using the actual tool results.

                If there are no BUY signals, report that honestly.
            """

    # 3. Invoke the agent asynchronously using agent.ainvoke().
    #    Pass a dictionary containing a messages list.
    #    Each message contains role and content.
    result = await agent.ainvoke({
        "messages": [
            {"role": "user", "content": question}
        ]
    })

    # 4. Print the result dictionary.
    print("Result:")
    for message in result["messages"]:
        message.pretty_print()

    # 5. Iterate through result["messages"].
    #    Use message.pretty_print() to inspect each message.


if __name__ == "__main__":
    asyncio.run(main())