from langchain.agents import AgentExecutor
from langchain.agents.format_scratchpad.openai_tools import format_to_openai_tool_messages
from langchain.agents.output_parsers.openai_tools import OpenAIToolsAgentOutputParser
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder


def build_agent_executor(llm, system_prompt, tools):
    """Wire up a tool-calling agent that receives the email text and its intent."""
    prompt = ChatPromptTemplate.from_messages([
        ("system", system_prompt),
        ("user", "{email_text}\nIntent: {intent}"),
        MessagesPlaceholder(variable_name="agent_scratchpad"),
    ])

    agent = (
        {
            "email_text": lambda x: x["email_text"],
            "intent": lambda x: x["intent"],
            "agent_scratchpad": lambda x: format_to_openai_tool_messages(x["intermediate_steps"]),
        }
        | prompt
        | llm.bind_tools(tools)
        | OpenAIToolsAgentOutputParser()
    )

    return AgentExecutor(agent=agent, tools=tools, verbose=True)
