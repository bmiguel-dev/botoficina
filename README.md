# 🚗 Oficinabot
### Sistema Inteligente de Orçamentos e Atendimento Automotivo via WhatsApp

<badge>PRIVATE REPOSITORY</badge>

O **Oficinabot** é uma solução proprietária desenvolvida em Python, projetada para automatizar o atendimento e o processo de cotação de peças automotivas por meio do WhatsApp.

A plataforma integra processamento inteligente de mensagens, identificação de veículos por placas, interpretação de solicitações e geração automatizada de orçamentos, proporcionando maior eficiência operacional e agilidade no atendimento ao cliente.

> **Propriedade Intelectual Protegida:** Este repositório contém código-fonte, arquitetura, componentes, estruturas e implementações proprietárias. Seu conteúdo é confidencial e destinado exclusivamente a pessoas expressamente autorizadas.

---

## 🏗️ Visão Geral da Arquitetura

O sistema foi desenvolvido com uma arquitetura modular, fundamentada em princípios de separação de responsabilidades, baixo acoplamento e alta coesão.

Sua organização permite a evolução independente dos componentes, facilitando a manutenção, a testabilidade e a expansão da plataforma.

### Componentes principais

| Componente | Responsabilidade |
|---|---|
| **Message Analyzer** | Interpretação e processamento de mensagens recebidas. |
| **Quote Calculator** | Processamento das regras comerciais e cálculo de orçamentos. |
| **WhatsApp Sender** | Gerenciamento da comunicação com a plataforma WhatsApp Business. |
| **Bot Repository** | Gerenciamento da persistência e recuperação de informações. |
| **API Layer** | Exposição dos endpoints e gerenciamento das requisições externas. |

*Os detalhes de implementação, estruturas internas e regras de negócio são confidenciais.*

---

## ⚙️ Principais Funcionalidades

- **Processamento de mensagens:** interpretação de solicitações enviadas por clientes via WhatsApp.
- **Identificação veicular:** reconhecimento de placas nos padrões brasileiro antigo e Mercosul.
- **Interpretação inteligente:** identificação de peças automotivas mesmo diante de variações ortográficas.
- **Geração de orçamentos:** processamento automatizado de solicitações e consolidação de valores.
- **Regras comerciais:** aplicação de condições específicas de precificação e descontos.
- **Integração com WhatsApp:** comunicação automatizada por meio da infraestrutura oficial da Meta.
- **Persistência de dados:** integração com banco de dados relacional para gerenciamento das informações operacionais.

---

## 🛠️ Stack Tecnológica

| Categoria | Tecnologia |
|---|---|
| Linguagem | Python 3.13 |
| Framework Backend | FastAPI |
| Banco de Dados | PostgreSQL |
| Driver de Banco | psycopg2 |
| Processamento de Texto | TheFuzz / Regex |
| Comunicação HTTP | HTTPX |
| Integração Externa | Meta Graph API |
| Infraestrutura | Render |

---

## 🔄 Fluxo Operacional

O funcionamento da plataforma é organizado em cinco etapas principais:

1. **Recepção:** recebimento de mensagens por meio da integração com WhatsApp Business.
2. **Interpretação:** identificação e estruturação das informações fornecidas pelo cliente.
3. **Consulta:** recuperação das informações necessárias para atender à solicitação.
4. **Processamento:** aplicação das regras comerciais e geração do orçamento.
5. **Resposta:** envio automatizado do resultado ao cliente pelo WhatsApp.

---


**Em breve vídeo do funcionamento do código.**


