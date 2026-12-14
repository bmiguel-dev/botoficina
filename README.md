# 🚗 Oficinabot
### Sistema Inteligente de Orçamentos e Atendimento Automotivo via WhatsApp

![Python](https://img.shields.io/badge/python-3.13-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-backend-009688)
![Evolution API](https://img.shields.io/badge/Evolution_API-WhatsApp-25D366)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

O **Oficinabot** é um sistema desenvolvido em Python, projetado para automatizar o atendimento e o processo de cotação de peças automotivas por meio do WhatsApp.

A plataforma integra processamento inteligente de mensagens, identificação de veículos por placas, interpretação de solicitações e geração automatizada de orçamentos, proporcionando maior eficiência operacional e agilidade no atendimento ao cliente. Além do atendimento aos clientes, o dono da oficina conta com um **modo administrativo (`/admin`)** para cadastrar peças e clientes e consultar o estoque direto pelo WhatsApp.

---

## 🏗️ Visão Geral da Arquitetura

O sistema foi desenvolvido com uma arquitetura modular, fundamentada em princípios de separação de responsabilidades, baixo acoplamento e alta coesão.

Sua organização permite a evolução independente dos componentes, facilitando a manutenção, a testabilidade e a expansão da plataforma.

### Componentes principais

| Componente | Responsabilidade |
|---|---|
| **Message Analyzer** | Interpretação e processamento de mensagens recebidas. |
| **Quote Calculator** | Processamento das regras comerciais e cálculo de orçamentos. |
| **WhatsApp Sender** | Gerenciamento da comunicação com o WhatsApp por meio da Evolution API. |
| **Bot Repository** | Gerenciamento da persistência e recuperação de informações. |
| **Admin Service** | Fluxo interativo administrativo (cadastros e estoque) no self-chat do dono. |
| **Bot Orchestrator** | Ponto de entrada que direciona cada mensagem ao fluxo correto (cliente ou admin). |
| **API Layer** | Exposição dos endpoints e gerenciamento das requisições externas. |

---

## ⚙️ Principais Funcionalidades

- **Processamento de mensagens:** interpretação de solicitações enviadas por clientes via WhatsApp.
- **Identificação veicular:** reconhecimento de placas nos padrões brasileiro antigo e Mercosul.
- **Interpretação inteligente:** identificação de peças automotivas mesmo diante de variações ortográficas.
- **Geração de orçamentos:** processamento automatizado de solicitações e consolidação de valores.
- **Regras comerciais:** aplicação de condições específicas de precificação e descontos.
- **Modo administrativo (`/admin`):** cadastro de peças, cadastro de clientes e alerta de estoque baixo, tudo por menu no WhatsApp.
- **Integração com WhatsApp:** comunicação automatizada por meio da Evolution API, executada em container Docker.
- **Persistência de dados:** integração com banco de dados relacional para gerenciamento das informações operacionais.
- **Cache de sessão e peças:** estado do fluxo admin e cache de peças em Redis, com invalidação automática após novos cadastros.
- **Testes automatizados:** suíte de testes com pytest.

---

## 🛠️ Stack Tecnológica

| Categoria | Tecnologia |
|---|---|
| Linguagem | Python 3.13 |
| Framework Backend | FastAPI |
| Banco de Dados | PostgreSQL |
| Driver de Banco | psycopg (v3) |
| Cache / Sessão | Redis |
| Validação de Dados | Pydantic |
| Processamento de Texto | TheFuzz / Regex |
| Comunicação HTTP | HTTPX |
| Integração com WhatsApp | Evolution API |
| Testes | pytest |
| Containerização | Docker / Docker Compose |
| Infraestrutura | Railway |

---

## 🔄 Fluxo Operacional

O funcionamento da plataforma para atendimento ao cliente é organizado em cinco etapas principais:

1. **Recepção:** recebimento de mensagens por meio da integração com a Evolution API (WhatsApp).
2. **Interpretação:** identificação e estruturação das informações fornecidas pelo cliente.
3. **Consulta:** recuperação das informações necessárias para atender à solicitação.
4. **Processamento:** aplicação das regras comerciais e geração do orçamento.
5. **Resposta:** envio automatizado do resultado ao cliente pelo WhatsApp.

---

## 🐳 Infraestrutura

A **Evolution API** roda em um container Docker, orquestrado com Docker Compose, e a aplicação é publicada no **Railway**.

---

## 🔐 Modo Administrativo (`/admin`)

O modo ADM é um fluxo interativo, controlado pelo **`AdminService`**, que roda no **self-chat do dono** (a conversa do dono com o próprio número do bot). Ele funciona como uma máquina de estados: o estado atual de cada sessão fica salvo no **Redis**, e cada mensagem enviada é tratada pelo handler correspondente a esse estado.

### Como entrar

Ao enviar o comando `/admin`, o `BotOrchestrator` chama o `AdminService` com `forcar_menu=True`, que abre o menu principal. Para sair, basta escolher a opção **4** do menu (ou **3** / **2** nas telas finais de cada fluxo).

### Menu principal

```text
1- Cadastro de peça
2- Cadastro de cliente
3- Estoque
4- Sair do modo ADM
```

### Diagrama do fluxo

```mermaid
stateDiagram-v2
    [*] --> MENU_PRINCIPAL : /admin

    MENU_PRINCIPAL --> AGUARDANDO_PECA : 1
    MENU_PRINCIPAL --> AGUARDANDO_CLIENTE : 2
    MENU_PRINCIPAL --> POS_ESTOQUE : 3 (consulta estoque baixo)
    MENU_PRINCIPAL --> [*] : 4 (sair)

    AGUARDANDO_PECA --> AGUARDANDO_PECA : dados inválidos / duplicada / modelo inexistente
    AGUARDANDO_PECA --> POS_PECA : peça cadastrada

    POS_PECA --> AGUARDANDO_PECA : 1 (cadastrar outra)
    POS_PECA --> MENU_PRINCIPAL : 2 (menu)
    POS_PECA --> [*] : 3 (sair)

    AGUARDANDO_CLIENTE --> AGUARDANDO_CLIENTE : dados inválidos / placa duplicada / modelo inexistente
    AGUARDANDO_CLIENTE --> POS_CLIENTE : cliente cadastrado

    POS_CLIENTE --> AGUARDANDO_CLIENTE : 1 (cadastrar outro)
    POS_CLIENTE --> MENU_PRINCIPAL : 2 (menu)
    POS_CLIENTE --> [*] : 3 (sair)

    POS_ESTOQUE --> MENU_PRINCIPAL : 1 (menu)
    POS_ESTOQUE --> [*] : 2 (sair)
```

### Estados da sessão

| Estado | Descrição |
|---|---|
| `MENU_PRINCIPAL` | Aguarda a escolha de uma das 4 opções do menu. |
| `AGUARDANDO_PECA` | Aguarda a linha com os dados da peça a ser cadastrada. |
| `POS_PECA` | Menu exibido após o cadastro de uma peça. |
| `AGUARDANDO_CLIENTE` | Aguarda a linha com os dados do cliente a ser cadastrado. |
| `POS_CLIENTE` | Menu exibido após o cadastro de um cliente. |
| `POS_ESTOQUE` | Menu exibido após a consulta de estoque baixo. |

### 1️⃣ Cadastro de peça

O dono envia **uma única mensagem** com 6 campos separados por vírgula:

```text
nome da peça, id modelo carro, valor, quantidade por carro, estoque, desconto
```

| Campo | Descrição |
|---|---|
| `nome da peça` | Nome da peça. |
| `id modelo carro` | ID do modelo de carro já cadastrado. |
| `valor` | Valor unitário da peça. |
| `quantidade por carro` | Quantas unidades o carro utiliza. |
| `estoque` | Quantidade disponível em estoque. |
| `desconto` | Desconto aplicado na compra de peças para mais de um carro. |

**Exemplo:**

```text
Pastilha de freio dianteira, 12, 89.90, 1, 25, 5
```

**Validações e respostas:**

- Quantidade de campos diferente de 6 → `Formato inválido` com a instrução do formato.
- Falha de validação do schema (`CadastroPecaSchema`) → `Dados inválidos: <motivo>`.
- Modelo de carro inexistente (violação de chave estrangeira) → `O modelo de carro ID X não existe no cadastro.`
- Peça já cadastrada para o modelo (violação de unicidade) → `A peça '...' já está cadastrada para esse modelo de carro.`
- Sucesso → o cache de peças do modelo é **invalidado**, o estado muda para `POS_PECA` e o bot pergunta o próximo passo.

Em qualquer erro, o estado permanece em `AGUARDANDO_PECA` para o dono poder corrigir e reenviar.

**Após o cadastro:**

```text
Peça cadastrada
Deseja cadastrar outra peça pressione 1
Deseja voltar ao menu do Bot pressione 2
Deseja sair do modo ADM pressione 3
```

### 2️⃣ Cadastro de cliente

O dono envia **uma única mensagem** com 5 campos separados por vírgula:

```text
placa, nome, id modelo carro, número de contato, cpf/cnpj
```

| Campo | Descrição |
|---|---|
| `placa` | Placa do veículo (padrão antigo ou Mercosul). |
| `nome` | Nome do cliente. |
| `id modelo carro` | ID do modelo de carro já cadastrado. |
| `número de contato` | Telefone do cliente. |
| `cpf/cnpj` | Documento do cliente. |

**Exemplo:**

```text
ABC1D23, João da Silva, 12, 27999998888, 12345678900
```

**Validações e respostas:**

- Quantidade de campos diferente de 5 → `Formato inválido` com a instrução do formato.
- Falha de validação do schema (`CadastroClienteSchema`) → `Dados inválidos: <motivo>`.
- Placa já cadastrada (violação de unicidade) → `A placa X já está cadastrada no sistema.`
- Modelo de carro inexistente (violação de chave estrangeira) → `O modelo de carro ID X não existe.`
- Sucesso → o estado muda para `POS_CLIENTE`.

**Após o cadastro:**

```text
Cliente cadastrado
Deseja cadastrar outro cliente pressione 1
Deseja voltar ao menu do Bot pressione 2
Deseja sair do modo ADM pressione 3
```

### 3️⃣ Estoque

Lista as peças com **estoque baixo** (menos de 10 unidades), no formato `nome ---- quantidade`:

```text
-----PEÇAS ESTOQUE BAIXO-------
Pastilha de freio dianteira ---- 4
Filtro de óleo ---- 7
----------------------------------------
pressione 1 para voltar ao menu principal
pressione 2 para sair do modo ADM
```

Se nenhuma peça estiver abaixo do limite, o bot responde `Nenhuma peça com menos de 10 unidades.`

### 4️⃣ Sair do modo ADM

Limpa o estado da sessão no Redis e responde `Modo ADM encerrado.`

### Tratamento de entradas inválidas

Opções fora do esperado não quebram o fluxo: o bot avisa `Opção inválida` e mantém o usuário no mesmo estado.

---

## 🗂️ Estrutura relacionada ao módulo ADM

```text
├── service/
│   ├── admin_service.py      # Fluxo interativo do modo ADM
│   └── servicesbot.py        # WhatsAppSenderService
├── schemas/
│   └── cadastro.py           # CadastroPecaSchema / CadastroClienteSchema
├── repositorio.py            # BotRepository (insert_part, insert_client, get_low_stock_parts)
├── cache.py                  # Estado admin e cache de peças (Redis)
└── testes_pytest_oficinabot/ # Testes automatizados (pytest)
```

---



