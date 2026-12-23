
import asyncio
import logging
import os

import discord
from ddgs import DDGS
from ddgs.exceptions import DDGSException
from deepagents import create_deep_agent
from deepagents.backends.filesystem import FilesystemBackend
from langchain.agents.middleware import TodoListMiddleware
from langchain.tools import tool
from langchain_chroma import Chroma
from langchain_ollama import ChatOllama, OllamaEmbeddings
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph.state import Command, CompiledStateGraph, RunnableConfig

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

logger = logging.getLogger("jumento_main")

ollama_base_url = "http://192.168.100.28:11434"

embeddings = OllamaEmbeddings(model="llama3", base_url=ollama_base_url)

vector_db = Chroma(
    collection_name="test_agent_memory",
    embedding_function=embeddings,
    persist_directory="./test_chroma_db"
)

model = ChatOllama(
    base_url=ollama_base_url,
    model="gemma4:12b",
)

@tool
def web_search_tool(query: str, max_results: int = 5) -> str:
    """Busca informações na internet."""
    try:
        # Tenta executar a busca
        results = DDGS().text(query, max_results=max_results)

        # Se results for vazio ou None, retorna aviso amigável
        if not results:
            return f"Nenhum resultado encontrado para a busca: '{query}'"

        return str(results)

    except DDGSException as e:
        # Captura o erro específico da biblioteca DDGS
        return f"Falha na busca web para '{query}'. Erro: {str(e)}"
    except Exception as e:
        # Captura qualquer outro erro inesperado
        return f"Erro inesperado ao buscar '{query}': {str(e)}"


tools = [web_search_tool]
checkpointer = InMemorySaver()
backend = FilesystemBackend()

agent = create_deep_agent(
    model=model,
    system_prompt=(
        "Você é um assistente útil e inteligente. Responda SEMPRE em português brasileiro.\n\n"
        "REGRAS:\n"
        "1. Para informações recentes ou fatos, use a ferramenta `web_search_tool`.\n"
        "2. Se o usuário pedir para você aprender uma nova tarefa reutilizável ou criar um procedimento padrão, "
        "use a ferramenta `create_skill_tool` para registrar essa habilidade em `./skills/`."
    ),
    backend=backend,
    tools=tools,
    checkpointer=checkpointer,
    middleware=[TodoListMiddleware()],
    skills=["./skills/"],
    interrupt_on={"web_search_tool": False, "write_file": True, "create_skill_tool": True}
)

async def send_split_message(channel, content: str, view=None, limit: int = 1900) -> None:
    """Divide textos longos em mensagens menores que o limite do Discord."""
    if not content:
        if view:
            await channel.send(view=view)
        return

    # Divide o texto em blocos de no máximo 'limit' caracteres
    chunks = [content[i:i + limit] for i in range(0, len(content), limit)]

    for i, chunk in enumerate(chunks):
        is_last = (i == len(chunks) - 1)
        # O botão (view) é enviado apenas na última mensagem
        current_view = view if is_last else None

        await channel.send(content=chunk, view=current_view)

class ApprovalView(discord.ui.View):
    def __init__(self, agent_instance: CompiledStateGraph, thread_config: RunnableConfig):
        super().__init__(timeout=60) # 1 minute timeout
        self.agent = agent_instance
        self.config = thread_config

    @discord.ui.button(label="Approve", style=discord.ButtonStyle.green)
    async def approve(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.send_message("✅ Decisão aprovada! Retomando execução...", ephemeral=True)
        self.stop()

        # FIX: Pass a dictionary with a "decisions" list
        resume_payload = {"decisions": [{"type": "approve"}]}
        response = await asyncio.to_thread(
            self.agent.invoke,
            Command(resume=resume_payload),
            config=self.config
        )

        if interaction.channel and isinstance(interaction.channel, discord.TextChannel):
            await handle_agent_response(interaction.channel, response, self.config)

    @discord.ui.button(label="Reject", style=discord.ButtonStyle.danger)
    async def reject(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.send_message("❌ Ação rejeitada pelo usuário.", ephemeral=True)
        self.stop()

        # FIX: Pass a dictionary with a "decisions" list
        resume_payload = {"decisions": [{"type": "reject"}]}
        response = await asyncio.to_thread(
            self.agent.invoke,
            Command(resume=resume_payload),
            config=self.config
        )

        if interaction.channel and isinstance(interaction.channel, discord.TextChannel):
            await handle_agent_response(interaction.channel, response, self.config)

async def handle_agent_response(channel: discord.TextChannel, response, config: RunnableConfig):
    # Check if the graph paused due to an interrupt
    state = agent.get_state(config)

    if state.next:  # The graph has pending steps (it was interrupted)
        # Extract the tool call details that caused the interrupt
        pending_tasks = state.tasks
        tool_call_info = "The agent wants to execute a protected tool action."
        if pending_tasks and pending_tasks[0].interrupts:
            tool_call_info = f"⚠️ **Approval Required:**\n```{pending_tasks[0].interrupts[0].value}```"

        view = ApprovalView(agent, config)
        await send_split_message(channel, tool_call_info, view=view)
    else:
        final_msg = response["messages"][-1].content
        await channel.send(final_msg)



async def run_agent_and_check_interrupt(channel, user_input: str, config: RunnableConfig):
    # Executa a chamada bloqueante do LLM em uma thread separada
    response = await asyncio.to_thread(
        agent.invoke,
        {"messages": [{"role": "user", "content": user_input}]},
        config=config
    )
    await handle_agent_response(channel, response, config)

discord_token = os.environ["DISCORD_TOKEN"]
discord_channel = 952259191492448288

discord_intents = discord.Intents.default()
discord_intents.message_content = True

discord_client = discord.Client(intents=discord_intents)

@discord_client.event
async def on_ready():
    logger.info(f'Bot conectado com sucesso como {discord_client.user}')

@discord_client.event
async def on_message(message: discord.Message):
    if message.author == discord_client.user:
        return

    logger.info(f'Nova mensagem recebida de {message.author}: {message.content}')

    if discord_client.user is None:
        return

    if discord_client.user.mentioned_in(message) or isinstance(message.channel, discord.DMChannel):
        config = RunnableConfig(configurable={"thread_id": str(message.channel.id)})

        async with message.channel.typing():
            await run_agent_and_check_interrupt(message.channel, message.content, config)

discord_client.run(discord_token, log_handler=None)
