from ddgs import DDGS
from ddgs.exceptions import DDGSException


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

# chamar a função web_search_tool
result = web_search_tool("Python programming")
print(result)
