# Como adicionar uma nova ferramenta

1. Crie (ou use) um módulo dentro do pacote do domínio, por exemplo `backend/app/computer/tools.py`.
2. Defina um modelo Pydantic com os argumentos. As descrições dos campos são enviadas ao modelo de IA.
3. Registre a função com `@registry.tool(...)`, escolhendo **nível** e **agente**.
4. Valide caminhos com `PathGuard` e aplicativos com uma lista de permitidos; nunca repasse texto da IA para um shell.
5. Importe o módulo em `app/core/container.py` (`build_container`) para que o registro aconteça.
6. Escreva testes em `backend/tests/`.

```python
from pathlib import Path
from pydantic import BaseModel, Field

from app.ai.tools import registry
from app.core.container import get_container
from app.security.permissions import PermissionLevel


class CreateFolderArgs(BaseModel):
    path: str = Field(description="Caminho absoluto da nova pasta, dentro dos diretórios permitidos")


@registry.tool(
    name="create_folder",
    description="Cria uma pasta.",
    level=PermissionLevel.CONTROLLED,
    agent="system",
    args=CreateFolderArgs,
)
def create_folder(args: CreateFolderArgs):
    target: Path = get_container().paths.resolve(args.path)  # lança PermissionError se fora da área
    target.mkdir(parents=True, exist_ok=False)
    return {"created": str(target), "exists": target.is_dir()}  # retorne evidência verificável
```

Para ações destrutivas, use `PermissionLevel.SENSITIVE` e forneça `summarize=lambda a: f"Excluir {a.path}"`: o texto aparece no diálogo de confirmação.

Regras:

- Funções síncronas rodam em thread; assíncronas são aguardadas. Ambas respeitam `timeout`.
- `PermissionError` vira status `blocked` na auditoria; outras exceções viram `error` e são explicadas ao usuário pela IA.
- Retorne dados que permitam à IA **verificar** o resultado (ex.: o caminho criado e `exists: true`).
