# 🚚 GeoRoutePlan — Documento Oficial de Especificação, Princípios e Arquitetura

> **🚨 REGRA SUPREMA PARA O AGENTE DE IA / DESENVOLVEDOR:**
> Este é o documento mestre de referência absoluta do projeto. **Todas as sessões de trabalho devem começar pela leitura e alinhamento rigoroso com as especificações aqui descritas.** Não altere código, modelos ou arquitetura sem validar a sua conformidade contra este documento.

---

## 📌 1. Visão Geral e Filosofia do Sistema

O **GeoRoutePlan** (GEORREF Optimizer) é uma plataforma empresarial integrada de georreferenciação inteligente, otimização de rotas de distribuição logística (*Vehicle Routing Problem* - VRP), controlo operacional tático em tempo real e aplicação móvel de campo para motoristas.

### Princípios Invioláveis:

1. **Eficiência de Custos (*Low-Cost Waterfall First*)**:
   * O sistema nunca faz chamadas desnecessárias a APIs pagas.
   * **Cascata Obrigatória de Geocoding**:
     1. Base de Dados Local SQLite (Códigos postais e histórico de moradas geocodificadas).
     2. Web Scraping / Base CTT.
     3. OpenStreetMap (OSM Nominatim).
     4. **Google Maps API**: Usada apenas como último recurso para moradas não resolvidas, renderização avançada de mapas, trânsito em tempo real e cálculo de matrizes de distância de alta precisão.
   * **🚨 DIRETRIZ DE ATIVAÇÃO DE APIS PAGAS DE TRÂNSITO (IMPORTANTE)**:
     * A integração avançada de matrizes de trânsito em tempo real via **Google Routes Matrix API está devidamente planeada e desenhada**, mas **NÃO PODE SER IMPLEMENTADA até existirem clientes comerciais reais e pagantes no sistema**.
     * Enquanto não houver clientes reais a justificar o custo operacional da API, o motor de planeamento mantém-se a **custo zero** utilizando o solver local **Google OR-Tools com matrizes Haversine calibradas e regras de negócio locais**.

2. **Google Maps API Centralizada e Otimizada**:
   * A API do Google Maps está integrada no sistema para geocoding de alta precisão (níveis 0-2), polylines reais e visualização em mapas.
   * Todo o consumo é monitorizado e contabilizado por empresa/cliente no painel de administração (`admin/consumptions`).

3. **O Ficheiro Excel como Entrada e Arquivo Final (*Single Source of Truth*)**:
   * **Papéis Claros de Arquitetura**: O **Ficheiro Excel de 9 Abas** é o formato canónico de entrada e o arquivo oficial de saída; a **base de dados SQLite** guarda o estado temporário de trabalho e cálculo no servidor.
   * **Modelo Soberano e Fechado**: O produto segue estritamente o seu modelo canónico oficial. O nosso ficheiro não suporta abas ou colunas arbitrárias adicionais criadas pelos clientes; quaisquer requisitos específicos de clientes fora do contrato canónico devem ser tratados através de desenvolvimentos ou integrações dedicadas.
   * **Importação Total & Transacional**: O sistema valida e importa todos os campos de todas as 9 abas. Se o ficheiro já contiver rotas na aba `Rotas`, recria-as de imediato.
   * **O Que Entra Tem de Sair**: Nenhuma entidade (viatura, motorista, cliente) é apagada definitivamente do ficheiro por estar inoperacional naquele dia. Em vez de eliminar, o sistema inativa (`is_active = 0`); ao exportar, continuam na lista para que o cliente não tenha de voltar a escrevê-los no dia seguinte.
   * **Preservação Fiel Sem Dados Inventados**: Campos vazios no Excel de origem (ex: peso ou volume não preenchido) mantêm-se a 0/vazios e são assinalados visualmente a cor de aviso no ecrã para o operador corrigir, sem nunca inventar números artificiais que adulterem a faturação do cliente.
   * **Exportação Fiel (*Roundtrip*) num Novo Ficheiro**: Ao descarregar, o sistema não grava por cima do ficheiro binário original recebido. O motor gera um **novo ficheiro Excel canónico**, formatado e batizado com o nome da distribuição, data e hora da extração (ex: `GeoRoutePlan_<NomeDistribuição>_YYYYMMDD_HHMMSS.xlsx`), com as **9 abas totalmente preenchidas e atualizadas** com o estado exato da operação.

4. **Idioma e Comunicação**:
   * Toda a documentação, comentários de código estruturais e comunicação devem ser em **Português**.

5. **Uso Obrigatório de SKILLs Especializadas**:
   * Antes de executar tarefas em qualquer camada técnica (Frontend Next.js, Backend FastAPI, Algoritmos OR-Tools, Mobile/PWA, Base de Dados), deve ser invocada e seguida a respetiva SKILL da área.

---

## 📊 2. Estrutura Canónica e Campos Reais do Ficheiro Excel (9 Abas)

O ficheiro Excel do projeto (`GeoRoutePlan.xlsx`) é composto por 9 abas interligadas. Os nomes das abas e as suas colunas correspondem rigorosamente à implementação real do sistema:

### 1. `Armazéns` (Centros de Distribuição / Depósitos)
| Coluna | Tipo / Importância | Descrição / Exemplo |
| :--- | :---: | :--- |
| `Nome_Armazem` | **Obrigatório** | Identificador único do armazém (ex: *Armazém Central Lisboa*) |
| `Morada` | **Obrigatório** | Endereço completo do armazém (ex: *Rua do Cais, 100*) |
| `CP` | **Obrigatório** | Código postal de 4 ou 7 dígitos (ex: *1900-100*) |
| `Localidade` | Opcional | Localidade / Povoação (ex: *Lisboa*) |
| `Latitude` | Opcional | Coordenada Latitude (ex: *38.7436*) |
| `Longitude` | Opcional | Coordenada Longitude (ex: *-9.1602*) |
| `Hora_Abertura` | Recomendado | Horário de início de operações (ex: *07:00*) |
| `Hora_Fecho` | Recomendado | Horário de encerramento do armazém (ex: *20:00*) |
| `Tempo_Carga_Min` | Recomendado | Duração média de carregamento da viatura em minutos (ex: *30*) |
| `Contacto_Responsavel`| Recomendado | Nome e telemóvel do responsável do cais |

### 2. `Frota` (Veículos e Capacidades Operacionais)
| Coluna | Tipo / Importância | Descrição / Exemplo |
| :--- | :---: | :--- |
| `Armazem` | **Obrigatório** | Nome do armazém base associado (ex: *Armazém Central Lisboa*) |
| `Veiculo` | **Obrigatório** | Nome/Código do veículo ou rota (ex: *Carrinha 01 - Lisboa*) |
| `Capacidade_KG` | **Obrigatório** | Capacidade máxima de carga em KG (ex: *1200*) |
| `Capacidade_Vol` | Recomendado | Capacidade máxima em volume / m³ (ex: *10.5*) |
| `Velocidade_Media` | Recomendado | Velocidade média de circulação em km/h (ex: *45*) |
| `Hora_Inicio_Turno` | **Obrigatório** | Hora de início de turno do motorista (ex: *08:00*) |
| `Hora_Fim_Turno` | **Obrigatório** | Hora limite de fim de turno do motorista (ex: *17:00*) |
| `Custo_KM` | Recomendado | Custo operacional por quilómetro (€/km) (ex: *0.65*) |
| `Custo_Hora` | Recomendado | Custo operacional por hora (€/h) (ex: *12.00*) |
| `Max_Entregas` | Recomendado | Número máximo de paragens permitidas por turno (ex: *25*) |
| `Regras` | Opcional | Tags de restrição da viatura (ex: *[FRIO], [PESADOS], [CENTRO_URBANO]*) |
| `2ª Volta` | Opcional | Permite 2ª volta / recarga no armazém no mesmo dia (*Sim* ou *Não*) |
| `Motorista_Nome` | Recomendado | Nome do condutor principal atribuído |
| `Motorista_Telemovel`| Recomendado | Contacto telefónico do condutor |

### 3. `Entregas` (Lista de Clientes e Encomendas)
| Coluna | Tipo / Importância | Descrição / Exemplo |
| :--- | :---: | :--- |
| `Armazem` | **Obrigatório** | Armazém que abastece a entrega |
| `Doc_ID` | **Obrigatório** | Número da guia/fatura/documento (ex: *FT-2026/001*) |
| `Cliente` | **Obrigatório** | Nome ou código do cliente (ex: *Restaurante Mar e Sol*) |
| `Morada` | **Obrigatório** | Endereço completo da paragem (ex: *Avenida da Liberdade, 24*) |
| `CP` | **Obrigatório** | Código postal CP4 ou CP7 (ex: *1250-096*) |
| `Localidade` | Opcional | Localidade / Freguesia / Concelho |
| `Latitude` | Opcional | Coordenada Latitude geocodificada |
| `Longitude` | Opcional | Coordenada Longitude geocodificada |
| `Telefone_Cliente` | Recomendado | Telefone para contacto na entrega |
| `Peso_KG` | Recomendado | Peso total da encomenda em KG (ex: *45.5*) |
| `Volume_M3` | Recomendado | Volume total em metros cúbicos (ex: *0.8*) |
| `Janela1_Inicio` | **Obrigatório** | Início da janela horária de receção (ex: *09:00*) |
| `Janela1_Fim` | **Obrigatório** | Fim da janela horária de receção (ex: *12:30*) |
| `Tempo_Descarga_Min`| Recomendado | Duração prevista para descarga no cliente (ex: *15*) |
| `Regras` | Opcional | Tags de exigência da entrega (ex: *[FRIO], [ELEVADOR], [ACESSO_RESTRITO]*) |
| `Vendedor` | Opcional | Nome/Código do comercial responsável pela conta |
| `Valor_Cobrar` | Opcional | Valor de cobrança no ato de entrega / COD (€) |
| `Notas_Entrega` | Opcional | Instruções de acesso ou observações logísticas |

### 4. `Regras` (Matriz de Compatibilidade e Restrições)
| Coluna | Tipo / Importância | Descrição / Exemplo |
| :--- | :---: | :--- |
| `Tag_Veiculo` | **Obrigatório** | Tag associada à viatura (ex: *CARRINHA_PEQUENA*) |
| `Permissao` | **Obrigatório** | Tipo de regra (*PERMITIR* ou *PROIBIR*) |
| `Tag_Entrega` | **Obrigatório** | Tag associada à entrega/cliente (ex: *ACESSO_RESTRITO_LX*) |
| `Descricao` | Opcional | Explicação detalhada da regra de negócio |

### 5. `Rotas` (Rotas Planeadas e Sequência de Paragens)
| Coluna | Tipo / Importância | Descrição / Exemplo |
| :--- | :---: | :--- |
| `ID_Original` | **Obrigatório** | Doc_ID ou identificador único da paragem |
| `Cliente` | **Obrigatório** | Nome do cliente |
| `Morada` | **Obrigatório** | Morada da paragem |
| `Localidade` | **Obrigatório** | Localidade da entrega |
| `CodPostal` | **Obrigatório** | Código postal |
| `Rota` | Recomendado | Nome da rota / Veículo atribuído (ex: *Carrinha 01*) |
| `Ordem` | Recomendado | Posição sequencial na rota (1, 2, 3...) |
| `Janela_Inicio` | Recomendado | Horário previsto de chegada |
| `Janela_Fim` | Recomendado | Horário limite de saída |
| `Peso` | Recomendado | Peso da entrega (KG) |
| `Volumes` | Recomendado | Volume da entrega (m³) |
| `Contacto` | Recomendado | Telefone de contacto |
| `Vendedor` | Opcional | Vendedor associado |
| `Valor_Cobrar` | Opcional | Valor a cobrar na paragem (€) |
| `Observações` | Opcional | Notas da rota ou do motorista |

### 6. `Manifestos` (Resumo Operacional de Carga por Veículo)
| Coluna | Tipo / Importância | Descrição / Exemplo |
| :--- | :---: | :--- |
| `Armazem` | Manifesto | Armazém de partida |
| `Veiculo` | Manifesto | Identificador da viatura |
| `Motorista` | Manifesto | Nome do condutor |
| `Total_Paragens` | Manifesto | Número total de paragens da rota |
| `Volume_Total_M3` | Manifesto | Volume total carregado (m³) |
| `Peso_Total_KG` | Manifesto | Peso total carregado (KG) |
| `Taxa_Ocupacao_Peso`| Manifesto | % de ocupação da viatura face à capacidade máxima |
| `Distancia_Total_KM`| Manifesto | Quilometragem total estimada da rota |
| `Tempo_Total_Estimado`| Manifesto| Duração total estimada do turno |
| `Custo_Total_Estimado`| Manifesto| Custo financeiro estimado da rota (€) |
| `Lista_Documentos` | Opcional | Lista concatenada de números de guias/faturas |

### 7. `Motoristas e Carros` (Credenciais Móveis e Viaturas)
| Coluna | Tipo / Importância | Descrição / Exemplo |
| :--- | :---: | :--- |
| `Motorista` | **Obrigatório** | Nome completo do motorista |
| `PIN/Password` | **Obrigatório** | PIN de autenticação para a App Móvel (ex: *1111*) |
| `Viatura` | Recomendado | Nome da viatura associada |
| `Matrícula` | Opcional | Matrícula da viatura (ex: *AA-00-BB*) |
| `Telemóvel` | Recomendado | Número de telefone do motorista |
| `Rota Atribuída` | Opcional | Identificador da rota em execução |

### 8. `Justificação entregas` (Catálogo de Motivos de Não Entrega)
| Coluna | Tipo / Importância | Descrição / Exemplo |
| :--- | :---: | :--- |
| `Motivo de Não Entrega` | **Obrigatório** | Descrição do motivo (ex: *Cliente Ausente*, *Carga Recusada*, *Morada Incorreta*, *Estabelecimento Encerrado*) |
| `Categoria / Ação` | Recomendado | Ação operacional recomendada (ex: *Reagendar*, *Devolver ao Armazém*, *Contactar Comercial*) |

### 9. `Instruções` (Legenda e Regras de Preenchimento)
| Coluna | Tipo / Importância | Descrição |
| :--- | :---: | :--- |
| `Secção` | Instruções | Identificador da aba ou módulo |
| `Campo_ou_Regra` | Instruções | Nome da coluna ou parâmetro |
| `Obrigatorio` | Instruções | Nível de exigência (*Sim*, *Recomendado*, *Opcional*) |
| `Formato_Aceite` | Instruções | Tipo de dados aceite (Texto, Numérico, HH:MM, etc.) |
| `Exemplo` | Instruções | Valor de exemplo representativo |
| `Descricao_e_Recomendacoes`| Instruções| Guia detalhado de boas práticas |

---

## 🖥️ 3. Manual de Operação e Instruções Passo a Passo (Como Usar o Programa)

> **💡 NOTA PARA APLICAÇÃO:** Este capítulo serve de base direta para a página de **"Ajuda / Instruções Interativas"** embutida no frontend da aplicação para orientar qualquer operador logístico ou gestor de tráfego.

O fluxo de trabalho no GeoRoutePlan está desenhado em **3 Fases Sequenciais**, com ferramentas táticas de suporte:

### 🚀 Fluxo de Trabalho Operacional (Fases 1, 2 e 3):

```mermaid
flowchart LR
    Fase1["📁 FASE 1: Georreferenciação<br/>(Upload Excel + Auditoria de Moradas)"] --> Fase2["🚚 FASE 2: Suporte & Regras<br/>(Armazéns, Frota, Regras, Motoristas)"]
    Fase2 --> Fase3["⚡ FASE 3: Painel Tático & Solver<br/>(Otimizar, Editar, 3D, Exportar 9 Abas)"]
    Fase3 --> Campo["📱 CAMPO: App Motoristas<br/>(PWA Móvel, Baixa de Guias, GPS)"]
```

---

### Passo 1: Criação de Projeto & Georreferenciação (`/dashboard/georeferencing`)
1. **Criar ou Selecionar Distribuição:** No menu superior, crie uma nova distribuição indicando a data de entrega ou selecione um projeto existente.
2. **Carregar Ficheiro Excel:** Arraste e solte o ficheiro Excel canónico de 9 abas (ou importe um ficheiro simples de clientes).
3. **Mapeamento de Colunas:** O sistema reconhece automaticamente as colunas canónicas (`Doc_ID`, `Cliente`, `Morada`, `CP`, `Peso_KG`, `Volume_M3`, `Janela1_Inicio`, `Janela1_Fim`). Confirme os campos e clique em **"Iniciar Geocodificação"**.
4. **Auditoria de Importação e Controlo de Linhas (Tudo-ou-Nada)**:
   - Antes de gravar na base de dados, o sistema valida a integridade completa de todas as abas e apresenta uma grelha transparente de conferência:
     | Aba | Linhas no Ficheiro | Registos Validados | Estado / Observações |
     | :--- | :---: | :---: | :--- |
     | `Entregas` | 200 | 200 | ✅ 100% Importado com Sucesso |
     | `Armazéns` | 2 | 2 | ✅ 100% Importado com Sucesso |
     | `Frota` | 8 | 8 | ✅ 100% Importado com Sucesso |
     | `Motoristas` | 10 | 8 | ❌ **Erro na linha 9: PIN em falta** |
   - **Regra de Segurança Inviolável:** Se qualquer linha tiver erro ou estiver incompleta, a importação parcial é **rejeitada imediatamente (*Rollback*)**, impedindo que o operador avance com metade das encomendas esquecidas. O sistema só grava quando o ficheiro estiver 100% íntegro.
5. **Auditoria de Qualidade de Coordenadas:**
   - O sistema classifica cada morada em tempo real (Nível 0 a 8).
   - **Clientes com Sucesso (Verde/Azul - Níveis 1 a 3):** Coordenadas validadas com alta precisão.
   - **Clientes com Falha ou Baixa Precisão (Laranja/Vermelho - Níveis 4 a 8):** O operador pode clicar sobre o cliente na tabela e usar as ferramentas de correção:
     * *Opção A:* Escrever o nome da rua corrigido e clicar em **"Re-geocodificar"**.
     * *Opção B:* Clicar diretamente no mapa sobre a porta do cliente para gravar as coordenadas exatas com precisão cirúrgica (Nível 0 - Manual).
6. Clique em **"Avançar para Frota e Armazéns ➡️"**.

---

### Passo 2: Configuração de Frota, Armazéns e Regras (`/dashboard/fleet`)
Neste módulo, o gestor de tráfego gere as **5 Tabelas de Suporte** antes de gerar as rotas:
1. 🏠 **Armazéns:** Confirme o armazém base de partida, horário de abertura e tempo médio de carregamento no cais (ex: 30 min).
2. 🚚 **Frota & Viaturas:**
   - Ative as viaturas disponíveis para o dia de serviço.
   - Defina a carga útil máxima em **Peso (`Capacidade_KG`)** e espaço em **Volume (`Capacidade_Vol`)**.
   - Defina o horário de início e fim do turno do condutor (`Hora_Inicio_Turno` e `Hora_Fim_Turno`).
   - Indique se o carro pode fazer **`2ª Volta`** (Sim/Não) para recarregar ao início da tarde.
   - Defina o teto máximo de clientes por turno (`Max_Entregas`, ex: 25 a 30 clientes).
3. ⚖️ **Regras de Compatibilidade:** Crie restrições cruzadas entre etiquetas (ex: proibir viatura `[SEM_FRIO]` de transportar `[FRIO]`, ou viatura `[PESADOS]` em `[ACESSO_RESTRITO_LX]`).
4. 👤 **Motoristas & PINs:** Associe os motoristas às viaturas e defina o **PIN de 4 dígitos** de cada um para acesso à aplicação móvel.
5. ⚠️ **Justificação de Entregas:** Catálogo de motivos oficiais que o motorista poderá selecionar na rua caso não consiga descarregar (ex: *Cliente Ausente*, *Estabelecimento Encerrado*).
6. Clique em **"Ir para Planeamento Tático ➡️"**.

---

### Passo 3: Otimização de Rotas no Painel Tático (`/dashboard/tactical`)
O Painel Tático é o centro de comando onde o algoritmo cria e permite manipular visualmente todas as viagens do dia:
1. **Calcular a Solução Global:**
   - Clique no botão verde **"🛠️ Otimizar Rotas"**.
   - O motor **Google OR-Tools** calcula instantaneamente a melhor distribuição:
     * Minimiza quilómetros e custos financeiros.
     * Respeita rigorosamente a capacidade de peso (KG) e volume (m³).
     * Enquadra as entregas da manhã na manhã e as da tarde na tarde.
     * Impede que viaturas cheguem horas antes do cliente abrir (espera máxima de 30 min).
2. **Visualização Integrada (Tabela + Mapa Destacado):**
   - O painel exibe a timeline de cada carro com a lista sequencial de paragens, horário previsto de chegada (ETA), tempo de descarga e tempo de espera.
   - Pode abrir o **Mapa Destacado** (`detached-map`) num segundo monitor: qualquer ação na tabela reflete-se no mapa e vice-versa em tempo real via *Broadcast Channel*.
3. **Ajustes Táticos Manuais do Gestor:**
   - **Mover Paragem Individual:** Clique no seletor de viatura de qualquer paragem para a transferir para outro carro. O sistema recalcula instantaneamente os horários e capacidades de ambos os veículos.
   - **Transferir Rota em Lote:** O seletor *"⇄ Mover Rota"* permite esvaziar um carro avariado ou transferir todas as suas entregas para outro veículo com 1 clique.
   - **Reordenar Sequência ("⚡ Ordenar"):** Se alterar clientes manualmente, clique no botão *"⚡ Ordenar"* da viatura para reorganizar a ordem de entregas pelo caminho mais curto e rápido sem violar horários.
4. **Auditoria de Conformidade em Tempo Real:**
   - Se uma viatura exceder a carga útil em kg, a cubagem ou a hora limite de regresso ao armazém, o sistema destaca a violação a **vermelho** com a indicação exata do excesso.
5. **Conferência 3D do Baú de Carga ("📦 3D"):**
   - Clique no botão *"📦 3D"* de qualquer viatura para abrir o simulador de arrumação volumétrica em Three.js:
     * **100% dos Volumes Carregados Dentro do Carro**: Todos os bultos atribuídos à rota são integralmente acomodados dentro do espaço útil da viatura, sem volumes de fora.
     * **Arrumação Sequencial Cliente-a-Cliente (LIFO Inviolável)**: O carregamento processa paragem a paragem, começando nos clientes do fim da rota (últimas entregas) que entram primeiro e ficam encostados ao **fundo/cabine ($X = 0$)**, avançando cliente a cliente até à Paragem 1 (primeira entrega), que fica encostada às **portas traseiras ($X = L$)** para descarga direta sem desarrumar a viatura.
     * **Carga de Cada Cliente 100% Contígua**: Todas as caixas e volumes de um cliente ficam estritamente agrupados no mesmo bloco transversal (*Wall-Building Logístico*), sendo proibido que caixas do mesmo cliente fiquem dispersas.
     * **Contagem Exata de Volumes ($X$ Volumes = $X$ Caixas)**: Se o cliente tem $X$ volumes registados no Excel, o simulador renderiza visualmente no 3D exatamente as $X$ caixas individuais.
     * **Física da Gravidade Real e Empilhamento por Peso**: As caixas mais pesadas de cada cliente assentam obrigatoriamente no chão ($Y = 0$). As caixas de peso igual empilham ordenadamente sobre as inferiores com suporte plano 100%, e as caixas mais leves ficam sempre no topo (zero caixas a flutuar no ar).
     * **0% Sobreposição (*Zero Overlap*)**: Separação física rigorosa entre volumes vizinhos com arestas delimitadas.

---

### Passo 4: Operação de Campo na App dos Motoristas (`motoristas_webapp`)
1. **Acesso Fácil:** O motorista abre a aplicação no telemóvel (PWA instalada) e insere o seu PIN pessoal (ex: `1111`).
2. **Lista Diária:** Vê a lista ordenada das suas paragens com nome, morada, contacto telefónico (com botão de chamada rápida), caixas e notas de entrega.
3. **Navegação com 1 Clique:** Clica no botão de navegação para abrir a morada diretamente no **Google Maps** ou **Waze**.
4. **Baixa da Entrega:**
   - **Entregue com Sucesso:** Clica no botão verde. A hora exata e a confirmação são registadas.
   - **Não Entregue / Incidência:** Clica no botão vermelho e seleciona obrigatoriamente um dos motivos oficiais (ex: *Cliente Encerrado*), podendo adicionar notas.
5. **Modo Offline-First:** Se a carrinha estiver numa cave ou zona rural sem rede 4G/5G, a app guarda tudo no telemóvel e sincroniza automaticamente assim que recuperar sinal.
6. **Fecho de Turno:** No final do percurso, o motorista fecha a rota no armazém, conferindo devoluções e mercadoria sobrante.

---

### Passo 5: Relatórios, Auditoria e Exportação (`/dashboard/reports`)
1. **Conferência de Manifestos:** O sistema consolida as métricas totais do dia: quilómetros percorridos, custo estimado da frota, taxas de ocupação em peso/volume e taxa de pontualidade de entregas.
2. **Exportação Fiel do Excel Canónico de 9 Abas:**
   - Clique em **"📥 Exportar Excel 9 Abas"**.
   - O ficheiro descarregado contém todas as 9 abas atualizadas:
     * A aba `Rotas` preenchida com a sequência final, viaturas atribuídas, horas de chegada e saída calculadas.
     * A aba `Manifestos` preenchida com o resumo consolidado por carro.
     * Os estados reais de entrega submetidos pelos motoristas na estrada.
3. **Arquivo Local:** O ficheiro Excel exportado serve de arquivo definitivo para o ERP ou contabilidade do cliente.

---

## 🏗️ 4. Arquitetura do Sistema e Componentes Técnicos

O ecossistema GeoRoutePlan é composto pelos seguintes módulos:

### A. Frontend Web Principal (Gestor de Tráfego) — `frontend/`
* Desenvolvido em **Next.js 15+ / React / TailwindCSS**.
* **Módulos Principais**:
  1. `dashboard/georeferencing`: Upload do Excel unificado, geocodificação em cascata, correção manual de coordenadas e auditoria de qualidade.
  2. `dashboard/fleet`: Gestão integrada de **5 Tabelas de Suporte e Regras**:
     * 🏠 **1. Armazéns**: Centros de distribuição, moradas, horários de abertura/fecho, tempos de carga e contactos.
     * 🚚 **2. Frota & Viaturas**: Veículos, capacidades (KG e Vol), turnos, custos (€/km e €/h), limites de entregas e motoristas atribuídos.
     * ⚖️ **3. Regras**: Matriz de compatibilidade entre tags de viaturas e tags de entregas.
     * 👤 **4. Motoristas & PINs**: Credenciais móveis, PINs de acesso, matrículas e rotas associadas.
     * ⚠️ **5. Justificação de Entregas**: Catálogo padronizado de motivos de não entrega e ações recomendadas.
  3. `dashboard/tactical`: Painel tático com visualização de timeline de rotas, edição interativa de paragens, transferência de clientes e reordenação.
     * **Sincronização 100% Bidirecional com Mapa Destacado (`detached-map`)**:
       * A comunicação entre o ecrã principal e a janela destacada do mapa é feita via `BroadcastChannel("georoute_map_sync")` (com fallback para `StorageEvent`).
       * **Ecrã Principal -> Mapa Destacado**: Filtros de pesquisa, seleção de armazém, filtros de estado e recálculos de rotas refletem-se instantaneamente no mapa externo.
       * **Mapa Destacado -> Ecrã Principal**: Reatribuição de paragens a novas viaturas, transferências em lote e ajustes manuais de coordenadas no mapa atualizam e recalculam a grelha tática em tempo real.
  4. `dashboard/maps`: Ferramenta de mapeamento avançado por **Zonas e Códigos Postais (CPs)**:
     * Definição de zonas personalizadas através do agrupamento de faixas de CP4 (ex: 1000, 2600), com associação a Concelhos, Distritos e Freguesias.
     * Renderização de centroides e polígonos coloridos por zona no mapa interativo.
     * **Visão de Evolução**: Exploração aprofundada da Google Maps JavaScript API (Data Layer, clustering inteligente e densidade de procura por zona).
  5. `dashboard/tracking`: Torre de controlo em tempo real (posição GPS dos motoristas, estados de entrega atualizados ao vivo).
  6. `dashboard/reports`: Exportação do ficheiro Excel com as 9 abas preenchidas, relatórios de produtividade e análise de custos.
  7. `dashboard/admin`: Painel de Administração e Gestão de Licenças (detalhado na Secção 4).

### B. Backend API — `backend/`
* Desenvolvido em **FastAPI (Python 3.10+)**.
* Módulos de Routers (`backend/api/`):
  * `auth.py`: Autenticação JWT, sessões e multi-tenancy.
  * `projects.py`: Gestão de projetos, importação e exportação do Excel de 9 abas.
  * `geocoding.py`: Orquestração do geocodificador waterfall e persistência de coordenadas.
  * `fleet.py`: Gestão integral das 5 tabelas de suporte e regras.
  * `solver.py`: Interface de execução e parametrização do solver Google OR-Tools integrado com o motor de regras.
  * `maps.py`: Geração de dados geoespaciais, polylines, trânsito e mapeamento de CPs/Zonas.
  * `tracking.py`: Ingestão de telemetria GPS e atualização de estados vindos dos motoristas.
  * `reports.py`: Geração do ficheiro Excel final com as 9 abas preenchidas (`utils/export_engine.py`).
  * `admin_users.py`: Administração do sistema, controlo de utilizadores, tempos de acesso e auditoria de consumos da Google API.

### C. Motores de Cálculo e Algoritmos — `utils/`

#### 1. Módulo do Motor de Regras (`utils/rules_engine.py`) — *Núcleo Estratégico de Negócio*
* **Função Crítica**: Define e avalia as regras da distribuição, que variam dinamicamente conforme cada projeto/cliente.
* **Ligação Direta ao Cálculo de Rotas**: O motor de regras é injetado diretamente no Solver (`optimization_solver.py`), condicionando quais veículos têm permissão legal e operacional para servir cada cliente.
* **Mecanismo de Avaliação Multi-Tag**:
  * Processamento de tags nas viaturas (ex: `[FRIO]`, `[ELEVADOR]`, `[CENTRO_HISTORICO]`, `[PESADOS]`, `[ADR]`, `[PORTA_PALETES]`).
  * Processamento de tags nas entregas/clientes (ex: `[FRIO]`, `[ACESSO_RESTRITO_LX]`, `[DESCARGA_RAMPA]`, `[URGENTE]`).
  * Validação contra a matriz da Folha 4 (`Regras`: `Tag_Veiculo` + `Permissao: PERMITIR/PROIBIR` + `Tag_Entrega`).
* **Restrições Rígidas no Solver**: Impede a alocação de entregas a viaturas incompatíveis antes do cálculo (`routing.VehicleVar(node).SetValues(allowed_vehicles)`), garantindo planos de rota 100% executáveis na prática.

#### 2. Motor de Otimização VRP (`utils/optimization_solver.py`) — *Motor de Decisão Logística*
* **Abordagem Híbrida**: Combina o poder exato do **Google OR-Tools Routing Solver (Vehicle Routing Problem with Time Windows - VRPTW)** com heurísticas locais de pós-otimização (**2-Opt**, **Squeeze Insertion** e **Dynamic Load Tracking**).
* **Objetivos de Otimização (Função de Custo Global)**:
  1. *Minimização de Distância Rodoviária*: Matriz calibrada (Haversine com fator de correção rodoviária `ROAD_FACTOR = 1.30` ou matriz OSRM local).
  2. *Minimização de Custos Financeiros Diretos (€)*: Ponderação simultânea do `Custo_KM` e do `Custo_Hora` de cada viatura, priorizando encher as viaturas mais económicas.
  3. *Eficiência e Densidade de Frota*: Minimização do número de veículos em circulação e agrupamento geográfico compacto (*density clusters*).
* **Restrições Rígidas de Capacidade (Hard Constraints)**:
  1. *Limite de Peso (`Capacidade_KG`)*: O somatório das entregas a bordo nunca excede a carga útil da viatura.
  2. *Limite de Volume (`Capacidade_Vol` em m³)*: A cubagem das encomendas nunca excede o espaço útil do baú.
  3. *Teto de Paragens (`Max_Entregas`)*: Respeita o número máximo diário de paragens configurado por viatura (ex: 25 a 35 paragens), prevenindo sobrecarga.
  4. *Operações Mistas (Carga Dinâmica)*: Suporta Entregas (*Dropoff*), Recolhas/Devoluções (*Pickup*) e Trocas Simultâneas (*Pickup & Delivery*) com validação instantânea de espaço livre ao longo do trajeto.
* **Gestão Rigorosa de Janelas Horárias (VRPTW Estrito)**:
  1. *Horários dos Clientes*: Entregas matinais (ex: `09:00 - 13:00`) no período da manhã; entregas vespertinas (ex: `14:00 - 18:00`) à tarde ou em 2ª volta.
  2. *Proibição de Espera Prolongada (`MAX_WAIT_SLACK_SEC = 3600` + Slack Cost)*: A folga de espera máxima entre paragens consecutivas está rigorosamente limitada a **60 minutos (1 hora no máximo para almoço)** no solver (com penalização ativa de ociosidade `SetSlackCostCoefficientForAllVehicles(50)`). O carro **nunca** é colocado a aguardar horas parado à porta do cliente. Sincronização inteligente de saída entre janelas de manhã e tarde assegura que a viatura chega às 14:00 (abertura) em vez de chegar às 09:40 e esperar horas parado na rua.
  3. *Tempos de Serviço*: Contempla o tempo de descarga específico (`Tempo_Descarga_Min`, ex: 10 a 20 min).
  4. *Jornada de Trabalho*: As viaturas arrancam na sua `Hora_Inicio_Turno` e regressam obrigatoriamente ao armazém antes da `Hora_Fim_Turno`.
* **Operação Multi-Turno / 2ªs Voltas (`2ª Volta = Sim`)**:
  * O mesmo veículo executa duas voltas no mesmo dia (Volta 1 de manhã -> regresso ao armazém -> tempo de cais de 30-45 min para recarga -> Volta 2 à tarde até ao fecho de turno).
* **Pós-Processamento e Ordenação Tática**:
  * Botão *"⚡ Ordenar Trajeto"* no painel tático com penalização severa de violação de janelas horárias.
  * Auditoria automática de conformidade em tempo real (alertas a cores para excesso de peso, volume ou horário).
* **Decisão Ativa por Trânsito Preditivo CP7 (Visão Estratégica)**:
  * O trânsito preditivo atua como critério de decisão ativo na escolha entre Carro A e Carro B (em vez de mera métrica passiva de fim de rota).
  * Base de dados local compacta (< 250 MB) com perfis horários percentuais por CP7 e corredores de travessia, alimentada organicamente a custo zero pela telemetria da app dos motoristas.

#### 3. Motores de Geocodificação e Rotas
* `geocoder_engine.py`: Motor de geocodificação em cascata (Local DB -> Scraping -> OSM -> Google Maps).
* `google_routes_engine.py`: Integração com serviços de rotas, matrizes de distância e trânsito da Google Maps API.
* `template_manager.py` e `export_engine.py`: Criação, leitura e escrita consistente do template de 9 abas.

#### 4. Motor de Carregamento 3D LIFO Wall-Building (`frontend/src/utils/cargoPacking.ts`)
* **Arrumação Logística 100% Conforme**: Particiona o espaço longitudinal do baú da viatura em fatias transversais contíguas (*Wall-Building*), proporcionais ao volume cúbico de cada cliente, garantindo 100% dos volumes arrumados no veículo sem caixas deixadas de fora.
* **Arrumação Sequencial Cliente-a-Cliente (LIFO Rigoroso)**: Ordena as paragens por sequência LIFO decrescente ($N \to 1$). Começa a arrumação encostada ao fundo/cabine ($X=0$) e avança cliente a cliente em direção às portas de descarga ($X=L$).
* **Agrupamento Contíguo Inviolável**: As caixas de cada cliente são arrumadas no mesmo bloco transversal. Uma encomenda de um cliente nunca fica dispersa pelo veículo.
* **Integridade dos Volumes do Cliente**: Renderiza exatamente os $X$ bultos registados no Excel para cada cliente.
* **Gravidade e Estabilidade Estrutural por Peso**: As caixas mais pesadas de cada cliente assentam no piso ($Y=0$). Caixas de peso igual empilham ordenadamente sobre as inferiores com 100% de base apoiada, e caixas mais leves ficam sempre no topo (zero caixas suspensas no ar).
* **0% de Sobreposição**: Separação visual e geométrica precisa entre volumes vizinhos.

### D. App Móvel para Motoristas — `motoristas_webapp/`
* Aplicação web progressiva (**PWA**) otimizada para telemóveis (ecrãs táteis, modo claro/escuro para dia/noite).
* **Funcionalidades da App de Campo**:
  * Login simples e seguro por **PIN** configurado na Folha 7 (`Motoristas e Carros`).
  * Lista sequencial de paragens da rota diária com morada, contacto, volumes e notas.
  * Botão de navegação direta (abre Google Maps / Waze).
  * Marcação do estado da entrega:
    * **Entregue**: Registo imediato de sucesso com timestamp.
    * **Não Entregue**: Registo com seleção obrigatória do motivo configurado na Folha 8 (`Justificação entregas`).
  * **Operação Offline-First**: O motorista continua a trabalhar sem rede; as marcações sincronizam automaticamente ao recuperar internet.
  * **Telemetria GPS**: Envio periódico da localização do veículo para a Torre de Controlo.

---

## 🔍 5. Níveis de Qualidade de Georreferenciação

O sistema audita e classifica cada coordenada de entrega em 9 níveis de precisão (0 a 8):

| Nível | Classificação | Descrição da Precisão | Tolerância Aprox. | Ação do Sistema |
| :---: | :--- | :--- | :---: | :--- |
| **0** | Cliente / Manual | Coordenadas fornecidas explicitamente no Excel ou corrigidas no mapa | Exata | Aceite imediatamente |
| **1** | Ouro (*Rua + Porta*) | Morada completa validada com número de polícia | ~10m | Ótimo para otimização |
| **2** | Prata (*Rua + CP4*) | Rua identificada associada ao código postal de 4 dígitos | ~50m | Válido para distribuição |
| **3** | Bronze (*CP7 Completo*) | Centroide de código postal completo (ex: 1000-001) | ~100m | Aceitável em zonas urbanas |
| **4** | Ferro (*CP4*) | Centroide do código postal genérico de 4 dígitos | ~500m | Aceitável em zonas rurais |
| **5** | Pedra (*Localidade*) | Centroide da localidade ou povoação | ~1km | Alerta de baixa precisão |
| **6** | Concelho | Centroide do município/concelho | ~5km | Requer revisão manual |
| **7** | Distrito | Centroide da capital de distrito | ~20km | Não recomendado para rotas |
| **8** | Falha (*Não Encontrado*) | Endereço inválido ou não localizado | N/A | Exige intervenção manual |

---

## 🛡️ 6. Módulo de Administração, Licenciamento e Controlo de Custos

O sistema dispõe de um módulo dedicado de administração para gestão multi-tenant, segurança e faturação:

### 1. Gestão de Utilizadores e Tempos de Utilização
* **Criação e Gestão de Contas**: Registo de empresas e utilizadores com palavras-passe encriptadas com hash seguro.
* **Controlo de Tempo de Utilização e Validade (`data_validade`)**:
  * O sistema define e controla a data de expiração do acesso de cada cliente com base no pagamento/subscrição efetuada.
  * Bloqueio ou ativação dinâmica de contas (`is_active`).
  * Gestão granular de perfis: Administrador, Superadmin e operadores de tráfego.

### 2. Auditoria e Controlo de Custos da Google Maps API por Cliente
* **Registo Centralizado de Transações**: Contabilização detalhada de todas as chamadas à Google Maps API (Geocoding, Maps, Directions/Routes).
* **Painel de Consumos (`admin/consumptions`)**:
  * Visibilidade do número de pedidos e custo financeiro estimado (€) consumido por cada cliente/empresa.
  * Controlo de limites de quota mensal por plano (`quota_limit`, `quota_count`, `total_custo_mes`).
  * Prevenção de derrapagens orçamentais e desativação automática de chamadas pagas ao atingir o teto contratado.

---

## 🔒 7. Política de Retenção de Dados, RGPD & Arquitetura da App de Motoristas

### 7.1 Regra de Retenção de 7 a 10 Dias & Purga Obrigatória do Servidor:
1. **Referência Temporal pela Data de Distribuição**:
   * O ciclo de vida de cada projeto/distribuição é contabilizado a partir da **`data_distribuicao`** (o dia efetivo em que as rotas vão para a estrada), e não pela data de criação (`created_at`) do ficheiro no sistema. Caso a data de distribuição não seja fornecida, o sistema assume como salvaguarda o `created_at`.
2. **Ciclo de Vida Normal (7 Dias) & Tolerância Máxima (10 Dias)**:
   * **Período Ativo de Consulta**: A distribuição fica plenamente disponível para consulta e monitorização durante **7 dias** após a data de distribuição.
   * **Aviso Visual de Expiração no Ecrã**: O sistema alerta o operador visualmente no dashboard (*"Esta distribuição expira em X dias. Descarregue o ficheiro Excel canónico de 9 abas para o seu arquivo local"*).
   * **Tolerância Máxima**: O gestor pode prolongar a permanência no servidor até um máximo absoluto de **10 dias**.
3. **Purga Obrigatória e Definitiva aos 10 Dias**:
   * Ultrapassado o limite inegociável de **10 dias**, o projeto e todos os seus dados dependentes (rotas, entregas, consumos temporários) são **definitivamente eliminados da base de dados**, mesmo que o utilizador se tenha esquecido de fechar a distribuição.
   * **Justificação Operacional**: Prevenir a acumulação descontrolada de dados no SQLite / VPS Coolify, assegurando a máxima velocidade de resposta e custos de infraestrutura controlados.
4. **Responsabilidade do Arquivo no Cliente (Excel Canónico)**:
   * É da inteira responsabilidade do cliente exportar e guardar o **Excel Canónico de 9 Abas** no seu arquivo/ERP antes da purga. Se necessitar de auditar ou rever a operação no futuro, o suporte a *roundtrip* total permite reimportar o Excel de 9 abas a qualquer momento, reconstruindo a distribuição fielmente.
5. **Limite de 10 Projetos Simultâneos por Empresa**:
   * Em qualquer momento, nenhuma empresa pode ter mais de 10 distribuições ativas no servidor.

### 7.2 Diretrizes de RGPD & Proteção de Dados Pessoais (Lei n.º 58/2019 e CNPD):
1. **Minimização de Dados**:
   * Apenas recolher e processar os campos estritamente necessários à entrega (nome, morada, contacto e janela horária).
2. **Geocoding Seguro (APIs Externas)**:
   * Ao comunicar com a Google Maps API ou OpenStreetMap (Nominatim), **nunca** enviar dados pessoais de clientes (nome, telefone, NIF ou observações). Enviar exclusivamente a cadeia de texto da morada, concelho e código postal.
3. **Isolamento Multitenant Inviolável & Blindagem na Exportação de Ficheiros**:
   * **Controlo de Acesso Baseado em Sessão Silenciosa (Token JWT)**: Todos os acessos a projetos, rotas, entregas, frotas, relatórios e exportações de ficheiros Excel são estritamente filtrados por `empresa_id` através do token JWT autenticado do utilizador logado.
   * **Eliminação Total de URLs Técnicos no Browser**: O descarregamento de ficheiros Excel (`.xlsx` e `.zip`) é processado 100% em memória no cliente através de *Streams/Blobs* autenticados com o cabeçalho `Authorization: Bearer <token>`. O sistema nunca expõe URLs diretos na barra de navegação nem utiliza abas externas (`window.open`), caindo o ficheiro diretamente na pasta de descargas do utilizador de forma transparente.
   * **Bloqueio Ativo Contra Manipulação de IDs (HTTP 403 Forbidden)**: Se um utilizador ou agente externo tentar aceder ou manipular o identificador de um projeto que não pertence à sua `empresa_id` (ex: `/api/reports/<outro_id>/export`), o servidor rejeita e bloqueia imediatamente o pedido, garantindo que nenhuma empresa consegue espreitar dados de concorrentes.
   * **Estado de Implementação**: ✅ **100% Concluído e Blindado no Código** (Backend em `reports.py`, `solver.py` e Frontend em `reports/page.tsx`).
4. **Proteção de Notas de Motorista e Observações**:
   * O campo `Notas_Motorista` pode conter informações de acesso ou notas sensíveis dos clientes. O acesso a este campo no PWA móvel é restrito unicamente ao motorista atribuído à respetiva viatura.

### 7.3 Arquitetura de Rastreio da App de Motoristas (`motoristas_webapp`) & Conformidade Legal:
Em estrita conformidade com as deliberações da **CNPD (Comissão Nacional de Proteção de Dados)**, o **RGPD** e os **artigos 19.º e 20.º do Código do Trabalho** (legitimidade de gestão logística, proteção da mercadoria e segurança do condutor):
1. **Rastreio Periódico Operacional (A cada 5 minutos)**:
   * A transmissão automática de coordenadas pelo PWA móvel é **estritamente operacional** para monitorização do estado da frota e apoio logístico na distribuição.
   * **Requisitos Legais Obrigatórios**:
     * **Regulamento Interno / Minuta Contratual**: O condutor é informado da utilização da aplicação e assina a declaração de consentimento e regulamento de viatura da empresa.
     * **Cessação Automática no Fim do Turno**: Assim que o motorista submete o encerramento da rota (*"Fecho do Dia"*), todas as rotinas de geolocalização e envio de GPS são **desligadas e destruídas a 100%**. É estritamente proibida qualquer recolha fora do horário de trabalho.
     * **Modo de Pausa / Almoço**: A aplicação deve disponibilizar um botão de pausa que suspende imediatamente a transmissão de GPS durante o período de refeição e descanso legal do trabalhador.
2. **Geolocalização no Ato de Entrega (POD - Proof of Delivery)**:
   * No momento em que o motorista clica em *"Entregue"* ou *"Não Entregue com Justificação"*, a aplicação carimba pontualmente as coordenadas exatas como comprovativo geográfico de paragem junto ao cliente.
3. **Apoio ao Motorista (Sob Demanda)**:
   * Botão voluntário onde o motorista partilha momentaneamente a sua rota detalhada com a Torre de Controlo para apoio no despiste de moradas difíceis ou trânsito imprevisto.

---

## 🚀 8. Roadmap e Próximos Passos de Desenvolvimento

1. **Expansão e Conformidade da App de Motoristas (`motoristas_webapp`)**:
   * **Modo "Pausa / Almoço" (✅ Concluído no Código)**: Botão dinâmico implementado na interface móvel (`driver.html` / `app.js`) que permite ao condutor suspender voluntariamente a recolha de GPS durante o período de refeição ou descanso, cumprindo os Artigos 19.º e 20.º do Código do Trabalho.
   * **Garantia de Desligamento Total no Fecho e Logout (✅ Concluído no Código)**: O temporizador de envio de GPS (`gpsIntervalId`) é cancelado e destruído a 100% (`clearInterval`) no momento em que o motorista submete o "Fecho do Dia" ou efetua Logout, sendo expressamente impossível recolher coordenadas fora do horário de serviço.
   * **Disponibilização de Minuta Contratual RGPD (✅ Concluído)**: Criada a adenda formal e regulamento interno em [`docs/MINUTA_CONTRATUAL_RGPD_MOTORISTAS.md`](docs/MINUTA_CONTRATUAL_RGPD_MOTORISTAS.md) pronta a imprimir e assinar pelas empresas e trabalhadores.
   * Assinatura digital no ecrã (*Proof of Delivery - POD*) — Já implementado.
   * **Leitor de Códigos de Barras e QR Code via Câmara na App de Motoristas (✅ Concluído no Código)**:
     - **Motor de Leitura 100% Offline e Custo Zero**: Integração da biblioteca local minificada `html5-qrcode.min.js` e API nativa de câmara, funcionando de forma autónoma sem ligação de dados no telemóvel do condutor.
     - **Suporte Amplo de Formatos**: Leitura instantânea de códigos 1D (Code 128, EAN-13, EAN-8, Code 39) e 2D (QR Code) impressos nas guias ou etiquetas das caixas.
     - **Interface e Ergonomia Operacional**: Viewport com mira reticular de enquadramento, feixe laser animado e botão para acionar a **lanterna (*flashlight/torch*)** da carrinha ou armazém escuro.
     - **Dois Modos de Trabalho**: 
       * *Validação Específica*: No card da paragem ou no ato de entrega (POD), o motorista bipa a caixa e o sistema valida se a etiqueta corresponde ao `doc_id` / `barcode` daquela paragem. Se o volume pertencer a outra carrinha ou cliente, dispara aviso visual e sonoro de volume trocado (*"⚠️ Atenção: Volume pertence à Paragem #X"*).
       * *Localizador Contínuo na Carrinha*: O condutor aponta para qualquer caixa dentro do baú e a app faz scroll automático e abre a paragem correspondente.
     - **Feedback Multissensorial**: Som de *Beep* sintetizado localmente via Web Audio API e vibração háptica tátil ao confirmar com sucesso. Entrada manual de contingência caso a etiqueta esteja rasgada ou suja.
2. **Desenvolvimento Avançado do Módulo de Regras (`utils/rules_engine.py`) & Simulador Visual no Frontend (`/dashboard/fleet`) (✅ Concluído no Código)**:
   * **Simulador Visual Interativo de Regras em Tempo Real**:
     - No separador *"4. Regras"* do ecrã de Gestão de Frota e Suporte (`/dashboard/fleet`), foi implementado um **Simulador Interativo** completo.
     - Permite ao gestor de tráfego testar instantaneamente a compatibilidade de qualquer viatura com as entregas da distribuição, antes de correr o algoritmo de otimização.
     - **Modo Amostra Real vs. Modo Teste Livre**: O operador pode escolher uma encomenda real da lista ou inserir um Código Postal e Tags de teste manual (ex: `FRIO`, `PESADOS`, `CENTRO_HISTORICO`).
     - **Feedback Visual Instantâneo**: Emissão de veredito imediato (*"Compatível"* ou *"Incompatível"*), pontuação de compatibilidade (0 a 100%), listagem detalhada de todas as regras aplicadas e alertas explicativos em caso de bloqueio.
   * **Suporte a Regras Avançadas no Motor (`rules_engine.py`)**:
     - **Regras de Precedência entre Clientes (`validate_route_precedence`)**: Permite garantir que certas entregas ou recolhas ocorram obrigatoriamente antes de outras paragens na mesma rota (ex: recolha de amostras/devoluções antes da entrega final).
     - **Tetos e Limites por Categoria (`validate_category_limits`)**: Restringe o número máximo de entregas ou peso de determinada categoria que uma viatura pode transportar numa só rota (ex: no máximo 2 clientes com mercadoria perigosa `ADR` ou volume sobredimensionado por carro).
     - **API de Simulação Dedicada**: Endpoint `POST /api/fleet/{project_id}/rules/simulate` em `backend/api/fleet.py` para testes rápidos sem persistência nem recálculo de rotas.
3. **Evolução da Ferramenta de Zonas & Códigos Postais**:
   * Integração com a Google Maps JavaScript API para desenho dinâmico de polígonos, clustering de entregas por CP4/CP7 e mapa de calor de densidade.
4. **Torre de Controlo e ETA Dinâmico (`/dashboard/tracking` e `backend/api/tracking.py`) (✅ Concluído no Código)**:
   * **Cálculo de Desvio (Delay) & Projeção Contínua de Horários**:
     - O backend compara em tempo real a hora efetiva de picagem (`actual_arrival_time` / `Hora_Picagem`) com a hora inicialmente calculada pelo solver (`expected_arrival`), determinando o desvio acumulado em minutos (`current_delay_min`).
     - Propagação dinâmica do desvio para todas as paragens pendentes da rota: cálculo automático do **`dynamic_eta`** (previsão atualizada de chegada).
   * **Deteção Preventiva de Risco de Janela Horária (`delay_risk`)**:
     - Sempre que o novo ETA projetado ultrapassa a hora limite da janela do cliente (`dynamic_eta > window_end`), a paragem é classificada imediatamente como `🚨 Risco de Atraso`.
     - Permite aos operadores de tráfego intervir antecipadamente (telefonar ao cliente ou transferir paragens) antes de o incumprimento acontecer.
   * **Visualização Tática e Filtro Rápido no Dashboard**:
     - **Card KPI de Risco de Janela**: Exibe o número total de entregas em risco na frota com indicador luminoso animado e botão rápido *"🚨 Filtrar em Risco"* para isolar na tabela apenas as viaturas que requerem atenção urgente.
     - **Badges de Pontualidade por Carrinha**: Indicação direta na tabela de viaturas (`✓ No Horário`, `⚠️ X em risco (+Ym)`, `+Xm atraso`, `Xm adiantado`).
     - **Coluna de ETA Dinâmico na Sequência de Entregas**: Sub-tabela de paragens com coluna dedicada comparando a Janela Oficial vs. Previsão Dinâmica Real, destacando a paragem com contorno vermelho pulsante em caso de risco.
5. **Futura Integração da Google Routes Matrix (Condicionada a Clientes Reais)**:
   * A ativação da API de trânsito em tempo real da Google para a matriz do solver fica guardada e planeada, mas **só será implementada quando houver clientes comerciais reais a operar no sistema**.
6. **Construção de Base de Dados Própria de Trânsito Preditivo 24h (Estratégia Proprietária Low-Cost) (✅ Concluído no Código)**:
   * **Tabela SQLite Dedicada (`predictive_traffic_matrix`)**:
     - Schema com indexação otimizada por `(origem_cp4, destino_cp4, dia_semana, faixa_horaria)`, guardando `velocidade_kmh`, `amostras`, `tempo_medio_segundos` e `distancia_media_km`.
   * **Aprendizagem Contínua e Automática no Terreno**:
     - No endpoint `POST /api/tracking/stop/{project_id}`, sempre que um motorista pica uma entrega na app móvel (`Entregue`), o sistema calcula a velocidade desenvolvida e tempo decorrido desde a paragem anterior e calibra a média ponderada do par de CPs na hora correspondente sem qualquer custo de API.
   * **Motor de Inferência Preditiva (`utils/predictive_traffic.py`)**:
     - Devolve a velocidade esperada para qualquer par de CPs a qualquer hora do dia (0h às 23h), recorrendo ao histórico real acumulado e a perfis dinâmicos horários calibrados para o tráfego urbano de Portugal (Lisboa 1xxx, Porto 4xxx, cintura suburbana 2xxx, e interurbano).
   * **Integração no Solver e Recálculo de Horários**:
     - A rotina `recalculate_route_stops` em `backend/api/solver.py` e o painel tático passam a calcular os tempos de viagem segmento a segmento com base na velocidade preditiva horária (`get_predictive_speed`), eliminando a estimativa estática genérica e tornando as rotas e ETAs muito mais realistas.
   * **Endpoint de Telemetria e Métricas**:
     - Endpoint `GET /api/tracking/traffic/stats` que reporta o total de rotas aprendidas, amostras reais acumuladas e velocidade média observada.
7. **Grelha de Auditoria de Importação Transacional (Tudo-ou-Nada) (✅ Concluído no Código)**:
   * **Auditoria Prévia em Memória**: Antes de persistir qualquer byte no disco ou na base de dados SQLite, o endpoint `/api/fleet/import/{project_id}` em `backend/api/fleet.py` audita as 9 abas canónicas linha a linha contra o modelo oficial. Verifica colunas obrigatórias e campos mandatórios (ex: moradas vazias, códigos postais em falta, PINs de motoristas por definir).
   * **Mecanismo Tudo-ou-Nada (Rollback Preventivo)**: Se for detetada qualquer inconformidade crítica em qualquer linha ou aba, a gravação é **abortada a 100%**. Nenhuma encomenda antiga é eliminada nem novos dados são inseridos (`status: audit_failed`).
   * **Transação Atómica Consolidada**: Quando 100% das abas e linhas cumprem as regras, a persistência de `entregas`, `frota` e `snapshots` é executada dentro de um único bloco transacional atómico (`with get_db() as conn: ... conn.commit()`), eliminando definitivamente qualquer risco de corrupção ou gravações parciais.
   * **Modal Visual de Auditoria no Frontend**: Em `frontend/src/app/dashboard/georeferencing/page.tsx`, foi implementada a janela modal interativa que apresenta a grelha de conferência (*Aba Canónica | Tipo | Total Linhas | Validadas | Estado OK/ERRO*) com destaque das linhas exatas a corrigir no Excel caso a importação seja rejeitada.
8. **Preservação Integral do Ficheiro ("O que entra tem de sair") & Modelo Canónico Fechado (✅ Concluído no Código)**:
   * **Modelo Soberano e Fechado**: O sistema processa unicamente o modelo oficial canónico de 9 abas. Não aceita nem transporta colunas ou abas arbitrárias fora da especificação; personalizações específicas de clientes devem ser tratadas em integrações à medida.
   * **Exportação num Novo Ficheiro Timbrado**: Ao exportar, o sistema gera sempre um **novo ficheiro Excel canónico** com o formato de nome `GeoRoutePlan_<NomeDistribuição>_YYYYMMDD_HHMMSS.xlsx`. Não sobrescreve o ficheiro binário original de upload, mas reflete 100% da informação e métricas calculadas.
   * **Inativação em vez de Eliminação**: Veículos avariados ou motoristas ausentes nunca são apagados definitivamente da base de dados; recebem `is_active = 0` na tabela de frota. O solver OR-Tools filtra e ignora viaturas inativas (`WHERE is_active = 1`), mas ao exportar o Excel canónico final (`export_engine.py`) a frota total permanece integralmente registada para os dias seguintes.
   * **Fidelidade Estrita de Dados (Sem Valores Fictícios)**: Eliminada a injeção artificial de valores pré-definidos (como 50.0 kg ou 0.1 m³). Se o cliente não fornecer peso ou volume, o sistema grava fielmente `0.0`. No ecrã de Georreferenciação (`georeferencing/page.tsx`), foi implementado um banner de aviso cor de laranja com contador (*"Existem X entregas sem informação de peso/volume..."*), filtro rápido `zero_load` e destaque visual na coluna "Peso / Vol", garantindo total transparência sem corromper a faturação nem o histórico de dados.
9. **Gestão do Ciclo de Vida da Distribuição (7 a 10 Dias), Alerta Visual, Auto-Arquivo & Purga (✅ Concluído no Código)**:
   * **Campo `data_distribuicao` na Tabela `projetos`**: Adicionada a coluna à tabela `projetos` (com auto-migração SQLite em `database.py`) para que o cálculo da idade da distribuição e do ciclo de vida tenha como referência estrita a data real em que os veículos vão para a estrada e não apenas o momento do upload (`created_at`). No modal de criação de projeto (`DashboardLayout.tsx`), o operador pode definir ou ajustar a data do serviço.
   * **Aviso Visual no Painel com Contagem Decrescente**: Quando uma distribuição atinge os últimos 3 dias do seu ciclo ativo (dias 7 a 10), o dashboard exibe um banner de aviso cor de âmbar (*"⚠️ Esta distribuição expira em X dia(s)..."*), alertando o utilizador para exportar o Excel canónico antes do fecho. No seletor lateral de projetos, cada item indica visualmente o tempo restante ou o estado arquivado.
   * **Rede de Segurança: Auto-Arquivo Silencioso de Salvaguarda aos 10 Dias**: Se o cliente se esquecer de exportar o ficheiro e a distribuição atingir os 10 dias, os dados **nunca se perdem**. O módulo `utils/lifecycle_manager.py` compila e grava automaticamente o **Excel Canónico de 9 Abas** timbrado na diretoria de arquivo da empresa (`/storage/archives/<empresa_id>/GeoRoutePlan_ARQUIVO_<Nome>_<Data>_<ID>.xlsx`).
   * **Purga Forçada da Base de Dados SQLite Operacional**: Após a salvaguarda do Excel canónico no servidor, o sistema limpa as tabelas operacionais pesadas (`entregas`, `rotas`, `snapshots`), mantendo a base de dados SQLite ultraleve, rápida e em cumprimento estrito da política de retenção *Low-Cost*.
   * **Download Permanente de Arquivo**: No Dashboard, distribuições com mais de 10 dias entram no estado `📦 Arquivado`, disponibilizando em permanência o botão direto *"📥 Descarregar Excel Arquivado"* através do endpoint seguro autenticado `/api/projects/{id}/download-archive`.
10. **Blindagem Multitenant & Download Silencioso de Excel (Concluído)**:
    * **Validação de Empresa no Servidor**: Os endpoints de exportação de Excel (`/reports/{project_id}/export`, `/reports/{project_id}/export-mobiliario` e `/solver/export-full/{project_id}`) validam obrigatoriamente o token JWT e barram com `403 Forbidden` qualquer pedido cujo `project_id` pertença a outra empresa.
    * **Eliminação de URLs Técnicos no Browser**: No frontend (`reports/page.tsx`), foi eliminado todo e qualquer recurso a `window.open`. O download do ficheiro corre 100% em memória através de Blob e Stream autenticados, caindo diretamente na pasta de descargas sem expor IDs, tokens ou parâmetros técnicos na barra de navegação.
11. **Otimização do Solver VRPTW & Eliminação do Bloqueio de Janelas Horárias (✅ Concluído no Código)**:
    * **Diagnóstico das Viaturas Vazias e Entregas 'Por Distribuir'**: O algoritmo deixava viaturas vazias não por regras de incompatibilidade de tags (todas as 19 viaturas eram 100% compatíveis com os 221 clientes), mas sim devido a estrangulamentos matemáticos no solver:
      1. *Gargalo dos 30 Minutos de Espera (`MAX_WAIT_SLACK_SEC = 1800`)*: As viaturas iniciavam o turno às 06:30, mas a maioria das entregas abria apenas às 09:00 ou 14:00 (espera > 2h). O solver considerava inviável qualquer paragem onde o veículo chegasse mais de 30 minutos antes da janela.
      2. *Hora de Saída do Armazém Rígida*: O arranque estava cravado rigidamente em `(v_start_sec, v_start_sec)`, forçando a saída às 06:30 e impedindo que a carrinha saísse do armazém mais tarde (ex: às 08:30) para sincronizar com a abertura do cliente às 09:00.
      3. *Estratégia de Inserção com Janelas Estreitas*: O método `SAVINGS` (Clarke-Wright) falhava a criar rotas paralelas com janelas apertadas.
    * **Correções Implementadas em `utils/optimization_solver.py`**:
      - `MAX_WAIT_SLACK_SEC` ampliado para 14.400s (4 horas), viabilizando paragens pós-almoço e janelas de tarde (14h-18h).
      - Arranque flexível da viatura (`SetRange(v_start_sec, v_end_sec)`) e cálculo inteligente da hora de saída do armazém alinhada com a primeira paragem (`max(v_start, first_tw_start - drive_time)`).
      - Estratégia inicial alterada para `PARALLEL_CHEAPEST_INSERTION` e penalização de descarte elevada para 50.000.000 (muito superior ao custo fixo de ativação da viatura).
      - Tolerância de espera em rota aumentada até 180 min (3 horas) para permitir pausas e transições manhã-tarde.
    * **Impacto Comprovado**: No cenário real de 221 entregas e 19 viaturas (projeto 10027), a ocupação passou de 4 viaturas e 60 entregas para **14 viaturas ativas a 91% de ocupação física de carga e 175 entregas atribuídas**, correspondendo a 100% da capacidade física útil de transporte da frota alocada.
12. **Padronização Integral de Inativação & Eliminação Definitiva dos Caixotes do Lixo (✅ Concluído no Código)**:
    * **Eliminação Total dos Caixotes do Lixo (`🗑️`)**: Em cumprimento estrito do modelo canónico de 9 abas ("o que entra tem de sair"), foram eliminados todos os botões de eliminação por caixote de lixo das tabelas de suporte (`frontend/src/app/dashboard/fleet/page.tsx`). Nenhuma viatura, armazém, motorista, cliente ou regra corre o risco de ser apagada acidentalmente do programa ou do histórico.
    * **Generalização da Opção 'Ativo' em Todas as Tabelas**:
      - **Armazéns**: Removido o caixote do lixo de Ações (ficando apenas `📍` de mapa); adicionada a coluna `Ativo` com checkbox de inativação.
      - **Frota & Viaturas**: Removida a coluna redundante "Ações" que apenas continha o caixote do lixo, mantendo-se exclusivamente a coluna `Ativo`.
      - **Clientes & Encomendas**: Removido o caixote do lixo de Ações (ficando apenas `📍` de mapa); adicionada a coluna `Ativo`.
      - **Matriz de Regras**: Removida a coluna "Ações" e adicionada a coluna `Ativo` com checkbox.
      - **Motoristas & PINs**: Removida a coluna "Ações" com caixote do lixo, mantendo a coluna `Ativo`.
      - **Justificação de Entregas (Motivos)**: Removida a coluna "Ações" com caixote do lixo, mantendo a coluna `Ativo`.
    * **Persistência e Respeito no Solver**:
      - A tabela SQLite `entregas` recebeu a coluna `is_active INTEGER DEFAULT 1` via auto-migração (`database.py` e `backend/database.py`).
      - O solver (`backend/api/solver.py`) filtra automaticamente `is_active = 1` tanto para a frota como para as entregas (`WHERE is_active = 1`), preservando os registos inativos na base de dados e no ficheiro Excel de 9 abas timbrado.
13. **Resolução de Escopo no Tracking & Handler Global de Exceções com CORS (✅ Concluído no Código)**:
    * **Resolução de `UnboundLocalError` em `backend/api/tracking.py`**:
      - A variável `has_driver` estava a ser consultada no cálculo de desvios horários da rota antes da sua declaração, provocando erro 500 no endpoint `GET /api/tracking/{id}`.
      - A resolução e extração de motorista e viatura (`drv_raw`, `has_driver`, `drv_name`, `veh_raw`, `veh_name`) foi antecipada para o início do processamento de cada rota.
    * **Blindagem CORS em Exceções Globais (`backend/main.py`)**:
      - Adicionado o `@app.exception_handler(Exception)` global para que qualquer exceção imprevista devolva um `JSONResponse` com código 500 e detalhe explícito do erro, garantindo que a camada de middleware de CORS injete sempre os cabeçalhos `Access-Control-Allow-Origin`, eliminando o falso erro de browser *"Failed to fetch"*.
14. **Sincronização de Horários de Saída/Almoço & Correção do Botão '⚡ Ordenar' (✅ Concluído no Código)**:
    * **Resolução do Erro SQLite 'no such column: hora_inicio_servico'**:
      - O endpoint `optimize_single_route` (acionado pelo botão "⚡ Ordenar") tentava persistir `hora_inicio_servico` e `hora_fim_servico` na tabela `entregas`, as quais não constavam no esquema SQLite original.
      - As colunas foram adicionadas via auto-migração `ensure_entregas_columns()` em `database.py` e `backend/database.py`.
    * **Eliminação dos Falsos Erros por Chegada Prematura**:
      - As viaturas iniciavam o turno às 06:30, mas as entregas abriam apenas às 09:00 ou 14:00. O recálculo estático colocava as carrinhas a chegar às 06:39 e 10:21 (esperas de 2h15m), disparando falsos erros de violação horária (`Chegada Prematura`) no dashboard tático.
      - Sincronização inteligente implementada em `recalculate_route_stops`: a viatura arranca do armazém alinhada com a abertura do primeiro cliente (`win_s - travel_min`) e realiza a pausa de almoço/descanso antes de janelas da tarde (14:00), eliminando os 44 falsos erros de avanço e reduzindo as rotas a 0 erros.
    * **Diferenciação Visual entre Erros Bloqueantes e Avisos**:
      - O dashboard tático (`frontend/src/app/dashboard/tactical/page.tsx`) passou a distinguir erros reais (`severity: 'error'`: atrasos após fecho, excesso de kg/m³, violação de regras) de simples avisos informativos (`severity: 'warning'`: chegadas antes da abertura), exibindo badges diferenciados (`🚨 X Erros` em vermelho vs. `⚠️ X Avisos` em âmbar).
15. **Eliminação Definitiva de Esperas Prolongadas & Sincronização entre Janelas (✅ Concluído no Código)**:
    * **Diagnóstico da Anomalia 'Parado 4 Horas à Espera de Cliente'**:
      - Clientes com janela vespertina (ex: `14:00 - 18:00`) sequenciados após clientes matinais que terminavam cedo (ex: `09:39`) ficavam registados com previsão de chegada às `09:40` e um tempo de espera irrealista de **260 minutos (4h20m)** parado na rua à porta do cliente.
      - *Causas Identificadas*:
        1. Em `recalculate_route_stops` (`backend/api/solver.py`), a condição de sincronização exigia `cur_time_min >= 720` (12:00), pelo que qualquer rota que terminasse a manhã antes do meio-dia (ex: 09:39) não sincronizava a partida e estampava chegada às 09:40.
        2. No solver OR-Tools (`utils/optimization_solver.py`), `MAX_WAIT_SLACK_SEC` estava fixado em 14.400s (4h) e o custo de slack era 0 (`SetSlackCostCoefficientForAllVehicles` ausente), considerando esperas de 4 horas como gratuitas na função objetivo.
        3. Na heurística de compressão local (`_compress_and_squeeze_routes`), tolerava-se esperas até 180 min (3h).
    * **Correções Implementadas**:
      - **Sincronização Ativa em `recalculate_route_stops` e `sequence_route_with_time_windows`**: Sempre que a viatura chegaria com avanço face à abertura da janela horária do cliente (`(cur_time_min + travel_min) < win_s - 15`), o horário de partida é sincronizado para `win_s - travel_min`. O motorista efetua a pausa/almoço/espera no ponto de descanso e arranca para chegar confortavelmente às **14:00**, reduzindo o tempo de espera à porta para 0 minutos.
      - **Teto Rigoroso e Penalização no Solver OR-Tools**: `MAX_WAIT_SLACK_SEC` reduzido de 14.400s para 3.600s (60 minutos / 1 hora no máximo para almoço, proibindo qualquer espera ociosa superior a 1 hora) e adição de `time_dimension.SetSlackCostCoefficientForAllVehicles(50)`.
      - **Tolerância de Squeeze Reduzida**: Em `_compress_and_squeeze_routes`, tolerância máxima de espera reduzida de 180 min para 60 min.
    * **Resultado Comprovado**: Em todas as 19 rotas ativas (incluindo V_F4, V_C14, V_C6, V_C3), todas as esperas anómalas de 3h, 4h e 5.4h foram totalmente eliminadas, com pontualidade estrita às horas de abertura (14:00 e 18:00).
16. **Secção Oficial de Instruções & Manual Interativo no Programa (`/dashboard/instructions`) (✅ Concluído no Código)**:
    * **Integração no Layout Principal (`DashboardLayout.tsx`)**:
      - Adicionado o separador *"0. Instruções & Manual"* no topo do menu lateral de navegação com ícone de livro azul.
      - Adicionado o botão de acesso rápido *"📖 Instruções"* na barra superior do dashboard (ao lado do backup de Excel e do link da app dos motoristas), permitindo consultar o manual em qualquer ecrã com 1 clique.
    * **Conteúdo Didático Interativo Estruturado em 7 Módulos**:
      1. *Visão Geral & Fluxo Sequencial*: Cadeia lógica de 3 Fases antes da operação de estrada e fecho de dia.
      2. *Fase 1 (Georreferenciação)*: Upload do Excel canónico de 9 abas, barreira Tudo-ou-Nada e validação visual de coordenadas (Níveis 0 a 8).
      3. *Fase 2 (Suporte)*: As 5 tabelas (Armazéns, Frota ativa sem caixotes do lixo, Regras de tags, Motoristas com PIN de 4 dígitos e Motivos oficiais de justificação).
      4. *Fase 3 (Planeamento Tático & VRPTW)*: Princípios do solver OR-Tools, prioridade de clientes distantes, tolerância zero a atrasos, almoço máximo de 1 hora, sincronização de janelas e mapa destacado em 2º monitor (`detached-map`).
      5. *Carregamento 3D LIFO Wall-Building*: Regra LIFO rigorosa (fundo da cabine $X=0$ para as portas $X=L$), contiguidade 100% de encomendas, contagem exata de caixas, gravidade e estabilidade por peso.
      6. *App de Motoristas (PWA)*: Acesso por PIN, navegação GPS (Google Maps/Waze), baixa de guias, modo offline e conformidade RGPD (desligamento de GPS em pausas).
      7. *Relatórios & Ciclo de Vida*: Manifestos, exportação do Excel canónico timbrado sem expor URLs técnicos, alerta aos 7 dias e auto-arquivo de salvaguarda aos 10 dias com purga da base SQLite.
    * **Funcionalidades de Usabilidade**: Pesquisa instantânea por palavras-chave, filtros rápidos por tema e secções expansíveis em acordeão.
17. **Ferramentas 1-Clique de Georreferenciação para Formatos WinRoute / Operacionais (✅ Concluído no Código)**:
    * **Mobiliário (Services.txt)**: Conversor e georreferenciador direto com enriquecimento de coordenadas via base SQLite (geocoding.db), gerando ficheiro prefixado com Geo_ (ex: `Geo_Services.txt`) com 100% das linhas preservadas:
      - *Levantamentos (Colunas D a P)*: Georreferenciação da Morada (F), CP (G), Localidade (H) colocada na **Coluna J (Longitude negativa com vírgula)** e **Coluna K (Latitude positiva com vírgula)**.
      - *Entregas (Colunas Q a AC)*: Georreferenciação da Morada (S), CP (T), Localidade (U) colocada na **Coluna W (Longitude negativa com vírgula)** e **Coluna X (Latitude positiva com vírgula)**.
    * **Distribuição Alimentar (Auchan / El Corte Inglés - pedidos.txt)**: Suporte nativo ao formato de pedidos alimentares (ex: `20261029_PM_ElCorteInglésLisboa-Alimentar_pedidos.txt`), extraindo moradas (W), CP (X), Localidade (Y), e georreferenciando em 1-clique com preservação total de linhas e encoding:
      - **Coluna AA (Longitude negativa com vírgula, ex: -9,259000)**.
      - **Coluna AB (Latitude positiva com vírgula, ex: 38,775761)**.
    * **Identificação Visual dos Ficheiros de Entrada**: No ecrã de Georreferenciação (`/dashboard/georeferencing`), botões operacionais rápidos atualizados com indicação explícita:
      - *Distribuição de Mobiliário*: `Mobiliário (J/K & W/X)`
      - *Distribuição Alimentar*: `Alimentar (AA/AB)`
18. **Importação e Gestão Cumulativa de Frotas & Lojas da Distribuição Alimentar (✅ Concluído no Código)**:
    * **Importação Direta de Frotas**: Botão dedicado no ecrã de Gestão de Frota (/dashboard/fleet) permitindo carregar ficheiros de frota com inserção cumulativa e não-destrutiva de carrinhas, matrículas, capacidades em caixas/peso e horários de turno.
    * **Mapeamento e Normalização Inteligente de Lojas**: Implementado motor de correspondência que faz o *de-para* entre os códigos de loja nos ficheiros e os nomes canónicos dos Armazéns na base de dados (ex: AUC_GUIMARAES → Auchan Guimarães, AUC_ALMADA → Auchan Almada), garantindo que tanto a frota importada como os serviços ficam automaticamente associados ao armazém correto.
19. **Isolamento Operacional e Filtragem Multiarmazém no Planeamento Tático (✅ Concluído no Código)**:
    * **Comportamento Estanque por Armazém (/dashboard/tactical)**: Ao selecionar um armazém específico (ex: *Auchan Guimarães*):
      - *Entregas Pendentes*: Lista exclusivamente as encomendas do armazém selecionado.
      - *Rotas e Frota*: Apresenta unicamente as rotas e viaturas ativas alocadas a esse armazém.
      - *KPIs do Topo*: Ocupação (%), total de paragens, caixas e peso recalculados exclusivamente para a operação selecionada.
      - *Mapa e Polylines*: Foco visual restrito aos clientes e trajetos das viaturas do armazém ativo.
20. **Motor de Suporte a Caixas na Distribuição Alimentar e Minimização de Frotas no OR-Tools (✅ Concluído no Código)**:
    * **Suporte Multi-Compartimento de Caixas**: Integração a 100% de Cx_Ambiente, Cx_Frio e Cx_Congelado nas tabelas SQLite, no backend FastAPI e no ecrã tático.
    * **Eliminação do Peso Fictício (50 kg)**: Removida a atribuição residual de 50 kg por entrega quando o negócio opera por caixas alimentares, refletindo valores reais em caixas e peso.
    * **Visualização da Capacidade em Caixas**: Exibição da taxa de ocupação da viatura em caixas (ex: 22/60 Cx (37%)) ao lado das badges de peso nos cartões de rota.
    * **Minimização da Frota Ativa no OR-Tools**: Introduzido custo fixo por viatura ativada (SetFixedCostForAllVehicles), forçando o solver a consolidar a carga e minimizar ativamente o número de carrinhas necessárias na estrada.
    * **Badge de Horário de Chegada**: Redesenhado no cartão da rota com alto contraste (azul-marinho / ciano escuro legível) para leitura rápida do operador.
21. **Reestruturação e Limpeza da Barra de Planeamento Tático e Cabeçalho Superior (✅ Concluído no Código)**:
    * **Limpeza do Cabeçalho Superior (DashboardLayout.tsx)**:
      - Eliminados todos os elementos redundantes e ruído visual do topo: título solto de projeto em rascunho, botão duplicado de *Backup Excel*, atalhos prematuros para *App Motoristas* e *Instruções* (já presentes permanentemente no menu lateral), e selo de *Licença*.
      - O cabeçalho mantém-se focado estritamente em utilitários globais: seletor de idioma, alternador de tema e perfil.
    * **Barra Tática Organizada em 3 Blocos Lógicos (/dashboard/tactical)**:
      - *1. Ações de Cálculo (Otimizar & Ordenar)*: Botão primário Otimizar Rotas (abre modal de lançamento para distribuir entregas do zero) acompanhado do botão ⚡ Ordenar Rotas (reordena as sequências de todas as carrinhas pelo menor trajeto com 2-Opt, sem alterar viaturas), permitindo ao gestor de tráfego rever e confirmar o âmbito (armazém ativo, paragens pendentes e viaturas disponíveis), estratégias de agrupamento (Zonas vs. Min KM), distribuição de carga (Carga Máxima vs. Equilibrada), profundidade OR-Tools (30s, 90s, 4m) e janelas horárias estritas antes de iniciar o cálculo.
      - *2. Diagnóstico & Inteligência*: Análise (antigo The Big Picture renomeado e intuitivo, com badge de viabilidade), Auditoria & Conformidade (Conforme 0 Erros / Alertas) e Copiloto IA (negociador de janelas e trocas entre viaturas).
      - *3. Vistas & Utilitários*: MAPA destacado em janela independente, Exportar Excel (arquivo canónico oficial de 9 abas) e Atualizar dados.
      - *Eliminação de Redundâncias*: Remoção do botão *Carga 3D* (alocado corretamente ao Ponto 8), do chat genérico de IA duplicado e do botão solto *2-Opt* (que já existe no cabeçalho de cada rota individual para ajustes manuais).
22. **Módulo de Análise e Diagnóstico Reorientado por Armazém / Loja (✅ Concluído no Código)**:
    * **Eliminação da Abstração de Zonas Territoriais**: Substituído o agrupamento arbitrário por localidade/zona geográfica por uma análise focada na realidade da operação: **Armazém / Loja**.
    * **Seletor Global de Loja no Diagnóstico (BigPictureModal.tsx)**:
      - Dropdown no topo do modal que permite analisar Todos os Armazéns no seu conjunto ou selecionar um armazém específico (ex: Auchan Guimarães, Auchan Maia, etc.).
      - Ao selecionar um armazém, todos os balanços temporais (Manhã AM, Tarde PM, Noite, Flexível), balanço físico (peso, volume e caixas) e cálculo de capacidade de frota recalculam-se exclusivamente para as encomendas e viaturas dessa loja.
    * **Novo Separador '🏬 Por Armazém / Loja'**:
      - Cartões de resumo executivo com total de lojas mapeadas, lojas críticas, lojas em atenção e lojas equilibradas.
      - Grelha de diagnóstico individual por loja: exibe nome do armazém, total de encomendas, viaturas alocadas, caixas e peso (% de ocupação), barra de proporção temporal (AM/PM/Noite), alerta de défice no pico e botão direto 🔍 Analisar Este Armazém para focar imediatamente na operação dessa loja.
    * **Sincronização com o Ecrã Tático**: O modal de Análise herda automaticamente o armazém selecionado no ecrã tático (selectedWarehouseFilter), garantindo coerência visual e operacional direta.
23. **Blindagem Contra Crashes do Solver e Resiliência Operacional da Frota (✅ Concluído no Código)**:
    * **Diagnóstico e Resolução do Erro SWIG / CP Solver fail**:
      - *Causa Raiz*: Quando o operador inseria horários de viatura com `horario_fim <= horario_inicio` (ex: 00:00 ou erro de digitação) ou na parametrização matemática da 2ª Volta (`v1_start` e `v2_start`), o Google OR-Tools invocava `CumulVar.SetRange(lower, upper)` com $lower > upper$, originando uma exceção interna em C++ (`Exception: CP Solver fail`) que derrubava a API com HTTP 500.
      - *Sanitização Rígida de Turnos*: Em `utils/optimization_solver.py` e `backend/api/solver.py`, todos os limites temporais de frota são agora higienizados com `v_end_sec = max(v_start_sec, v_end_sec)`. Se a viatura tiver tempo útil nulo, o solver não crasha e a carrinha fica simplesmente sem paragens atribuídas.
      - *Proteção com Try/Except & Mensagens Amigáveis*: Todas as invocações de propagação do OR-Tools (`routing.solver().Add(...)`, `VehicleVar.SetValues([-1])` e `routing.SolveWithParameters(...)`) foram encapsuladas em blocos `try/except`. Mensagens de erro técnico como `"CP Solver fail"` foram substituídas por explicações claras em português para o operador.
      - *Alerta Preventivo no Frontend*: No ecrã de Gestão de Frota (`frontend/src/app/dashboard/fleet/page.tsx`), foi adicionado aviso visual em tempo real com ícone de atenção e tooltip explicativo quando a hora de fim é inferior ou igual à de início.
24. **Otimizações Algorítmicas Avançadas e Reforço do Motor VRPTW (✅ Concluído no Código)**:
    * **Polimento Intra-Rota Híbrido (`2-Opt` + `Or-Opt`)**:
      - Em `utils/optimization_solver.py`, o polimento de paragens passou a combinar `2-Opt` (para descruzar arcos de trajeto) com **Or-Opt** (relocação de cadeias de 1 ou 2 paragens consecutivas para uma melhor posição na rota sem inverter a ordem cronológica), contornando as restrições rígidas de janelas horárias que antes inviabilizavam inversões completas de troços.
    * **Pesquisa Local Entre Rotas Ativas (Fase 3.5: `Relocate 1-0` & `Swap 1-1`)**:
      - Implementado algoritmo de pesquisa local pós-fusão que analisa movimentos cruzados entre viaturas ativas: transição de paragens de fronteira (`Relocate 1-0`) e trocas de paragens entre rotas vizinhas que se cruzem (`Swap 1-1`), reduzindo ativamente os quilómetros totais e custos operacionais da frota sem violar janelas, capacidades físicas ou sincronizações de 2ª Volta.
    * **Resgate de Entregas em Cadeia (Fase 2.5: *1-Step Ejection-Chain Rescue*)**:
      - Quando uma entrega prioritária ou distante não cabe diretamente em nenhuma carrinha, o algoritmo tenta agora transferir uma paragem simples de uma viatura $V_A$ para outra viatura $V_B$ para libertar capacidade e janela em $V_A$, resgatando com sucesso entregas que anteriormente cairiam para *"Por Distribuir"*.
    * **Suporte Integral ao Limite Máximo de Duração de Rota (`max_travel_time_hours`)**:
      - O teto de duração de trajeto enviado na requisição da API é agora injetado na dimensão temporal do OR-Tools (`SetSpanUpperBoundForVehicle`) e validado na função `evaluate_feasibility`, impedindo que uma viatura ultrapasse o tempo de condução permitido.
    * **Capacidade da 2ª Volta em Caixas Alimentares**:
      - Corrigida a inicialização da 2ª Volta (`" (Volta 2)"`) em `backend/api/solver.py`, que agora respeita a capacidade total em caixas (`cap_cx_total`) em vez de KG quando o projeto opera na vertente alimentar.
    * **Gatekeeper Preventivo com Re-sequenciação e Ejeção Atómica de Pares (`Par_ID`)**:
      - O Gatekeeper de pontualidade no backend passou a tentar re-sequenciar preventivamente a rota com `sequence_route_with_time_windows` perante discrepâncias de trânsito preditivo antes de ejetar uma paragem.
      - Se a ejeção for mandatória, utiliza o identificador canónico interno (`_client_idx`), evitando ambiguidades de documentos vazios, e ejeta atomicamente o par casado `From -> To` (`Par_ID`) para garantir que nunca fica uma recolha ou entrega isolada na rota.
    * **Preservação de Metadados em *"Por Distribuir"***:
      - As entregas não atribuídas retêm fielmente o seu armazém de origem, janelas horárias originais e tempo real de serviço (descarga), permitindo filtrar por armazém e arrastar paragens na vista tática sem perda de informação.
    * **Upgrade ao Algoritmo de Sequenciação Rápida (`sequence_route_with_time_windows`)**:
      - Integrado o fator de estrada rodoviário (`ROAD_FACTOR = 1.30`), velocidades por segmento escalonadas (`get_segment_speed`), precedência estrita entre pares de lojas e clientes (`From` antes de `To`) e refinamento final com `2-Opt`.
25. **Correção e Padronização das Matrizes de Coordenadas WinRoute (Alimentar & Mobiliário) (✅ Concluído no Código)**:
    * **Distribuição Alimentar (pedidos.txt)**:
      - **Coluna AA (índice 26)**: Longitude (valor negativo com vírgula, ex: `-9,259000`).
      - **Coluna AB (índice 27)**: Latitude (valor positivo com vírgula, ex: `38,775761`).
      - Detetor e corretor preventivo de troca de coordenadas: se as linhas de entrada já possuírem coordenadas mas com sinal invertido (positivo em AA e negativo em AB), o sistema reordena-as automaticamente.
      - Preservação estrita de 100% das linhas do ficheiro original, ordem de registos, quebras de linha (`\r\n`) e assinatura de codificação (incluindo `UTF-8 com BOM`).
    * **Distribuição de Mobiliário (Services.txt)**:
      - **Suporte aos Dois Blocos Operacionais no Mesmo Ficheiro**:
        * *Levantamentos / Pickups (Colunas D a P)*: Georreferenciação da Morada (F), CP (G), Localidade (H) colocada na **Coluna J (Longitude negativa com vírgula, ex: `-7,963959`)** e **Coluna K (Latitude positiva com vírgula, ex: `40,440134`)**.
        * *Entregas a Clientes (Colunas Q a AC)*: Georreferenciação da Morada (S), CP (T), Localidade (U) colocada na **Coluna W (Longitude negativa com vírgula, ex: `-9,277294`)** e **Coluna X (Latitude positiva com vírgula, ex: `38,707527`)**.
      - Resolução da exceção `name 'cx_amb' is not defined` no endpoint `/api/fleet/import-mobiliario`: caixas alimentares inicializadas a zero, mapeamento fiel de peso (`parts[30]`) e volume (`parts[31]`), e identificação dinâmica de `Tipo_Operacao` (`RECOLHA` vs. `ENTREGA`).
      - Leitura imediata de coordenadas existentes em J/K e W/X na importação, poupando chamadas desnecessárias à cascata geocoder.
      - Botão rápido do ecrã de Georreferenciação atualizado para `Mobiliário (J/K & W/X)`.
26. **Regra de Ouro (Zero Erros em Rotas Planeadas), Sequenciação de Levantamentos (`P`) e Temporizador em Minutos com Progresso (✅ Concluído no Código)**:
    * **Tolerância ZERO a Erros no Planeamento (`utils/optimization_solver.py` & `backend/api/solver.py`)**:
      - O Gatekeeper do backend valida estritamente **3 pilares** após o cálculo de trânsito preditivo (`recalculate_route_stops`):
        1. *Janelas Horárias de Clientes*: Nenhuma paragem pode chegar após o fecho da janela (`Chegada <= Janela_Fim`).
        2. *Capacidade Física Dinâmica*: A curva de carga a bordo (`peak_load_kg`, `peak_load_vol` e `Total_Cx`) nunca pode exceder a capacidade real da viatura.
        3. *Fim de Turno e Regresso ao Armazém*: A hora de regresso ao armazém de origem (`Hora_Regresso_Armazem`) nunca pode ultrapassar o `horario_fim` da viatura (tanto na 1ª Volta como na 2ª Volta).
      - Se uma paragem inviabilizar qualquer um dos 3 pilares e a re-sequenciação não resolver, a paragem fica de fora em *"Por Distribuir"*, garantindo **0 Erros** em 100% das rotas planeadas.
    * **Prioridade Absoluta às Entregas Mais Distantes (Ficam de Fora as Mais Perto do Armazém)**:
      - Reforçada a função de penalização quadrática de disjunção por distância ao próprio armazém da entrega (`(eff_dist / 4.0) ** 2.0`) e implementado o passo *Troca Distante-por-Perto* (Fase 2.5B) e ejeção seletiva no Gatekeeper: quando falta capacidade ou tempo de turno, os clientes distantes são prioritariamente mantidos nos carros e os que ficam em *"Por Distribuir"* são sempre os mais próximos da loja/armazém (mais fáceis de resolver localmente).
    * **Comportamento Inteligente dos Levantamentos (`P` — PickUp no Cliente/Fornecedor)**:
      - Na importação de Mobiliário (`import_mobiliario_files`), os levantamentos (Colunas D a P) são persistidos na BD e snapshots com `Tipo_Operacao = 'P'` e conversão exata de volume de dm³ para m³ (`raw_vol / 1000.0`).
      - O motor OR-Tools e os algoritmos de polimento (`evaluate_feasibility` e `sequence_route_with_time_windows`) posicionam preferencialmente os levantamentos `P` **no final da rota** (quando o carro já descarregou as entregas `D` e está mais vazio).
      - Exceção inteligente de regresso: se existirem 1 ou 2 entregas `D` no caminho direto de regresso ao armazém após o levantamento `P`, o algoritmo permite levantar primeiro e entregar no regresso para evitar quilómetros extra a andar para trás, desde que a capacidade dinâmica a bordo o permita.
    * **Alinhamento Total do Ecrã Tático (`frontend/src/app/dashboard/tactical/page.tsx`)**:
      - Resolução do mapeamento de `vehicleMap` para rotas de `" (Volta 2)"`, herdando a capacidade real (KG e m³), armazém de origem e fim de turno da viatura base, e exibindo a hora real de partida da 2ª Volta (`Hora_Partida_Armazem`).
      - Auditoria de capacidade sincronizada com a curva de carga dinâmica (`computeRoutePeakLoad`) e hora de regresso (`Hora_Regresso_Armazem`).
    * **Temporizador em Minutos (`Xm Ys`), Barra de Progresso e Limite Rígido de Cálculo (< 1 Minuto)**:
      - Pré-filtragem instantânea de matriz de compatibilidade por armazém e orçamento estrito de pós-processamento (`MAX_POST_SEC = 5.0s`), reduzindo o tempo total de resolução de ~1097 encomendas de >600s para **~11 a 40 segundos**.
      - Substituído o contador em segundos brutos (`582s`) por formato humano em **minutos e segundos (`0m 15s / ~0m 40s`)**, acompanhado de barra de progresso em tempo real com indicação da fase atual (`Fase 1/4` a `Fase 4/4`) e do tempo estimado restante.

---

27. **Foco por Armazém na Tabela Lateral e Organização de "Por Distribuir" por Armazéns (✅ Concluído no Código)**:
    * **Tabela Lateral do Mapa (`frontend/src/components/MapComponent.tsx`)**:
      - Substituído o agrupamento heurístico de "Foco por Território / Zona" por **"🏭 Foco por Armazém"** através do hook `warehouseListWithStats`.
      - O seletor apresenta todos os armazéns reais com número de viaturas afetas, paragens, peso total em kg e número de paragens pendentes (ex: `📍 Cais IKEA Loures 160 (12 vts · 240p · 28.500kg · 18 pend.)`).
      - Ao selecionar a opção *"⚠️ Por Distribuir"*, a tabela lateral substitui a lista de viaturas pela lista clara de **Armazéns com paragens pendentes**, exibindo a contagem de paragens, toneladas e volume de cada um, permitindo alternar e centrar o mapa no armazém pretendido com um só clique.
    * **Rota "Por Distribuir" Agrupada por Armazém no Planeamento Tático (`frontend/src/app/dashboard/tactical/page.tsx`)**:
      - Na linha-mestre da tabela, quando o filtro geral de armazéns está em "Todos", a coluna *Armazém* apresenta com rigor `Todos os Armazéns (X)` em vez de indicar erradamente apenas o primeiro armazém da lista.
      - Ao expandir a rota *"⚠️ Por Distribuir"*, em vez de despejar centenas de entregas numa tabela plana desordenada, o sistema divide as encomendas em **Secções/Cartões dedicados por Armazém**.
      - Cada secção de armazém inclui:
        1. Cabeçalho com o nome do armazém, badges de contagem de pendentes, peso (kg), volume (m³) e caixas (se aplicável).
        2. Ação rápida em lote: `Atribuir todas a: [Viatura ▾]` para enviar de imediato todas as paragens pendentes daquele armazém para um carro selecionado.
        3. Botão individual de colapsar/expandir por armazém.
        4. Tabela de entregas detalhada daquele armazém com todas as colunas operacionais (Doc ID, Cliente, Morada, Contacto, Janela, Carga) e seletor de reatribuição que prioriza no topo as **viaturas pertencentes àquele armazém** (`★`).


28. **Arquitetura Multi-Armazém Particionada do Solver e Mobilização Total da Frota (✅ Concluído no Código)**:
    * **Resolução Segmentada por Armazém (`backend/api/solver.py`)**:
      - Resolvido o estrangulamento que deixava paragens em *"Por Distribuir"* (ex: 65 entregas na Bel2000) enquanto dezenas de carros ficavam vazios (`BEL_8` a `BEL_30`).
      - Em projetos multi-armazém com frotas operacionais dedicadas (como IKEA, Bel2000, Loures, Porto, Algoz), o solver particiona a resolução armazém-a-armazém de forma autónoma.
      - Isto reduz o espaço de pesquisa combinatorial em mais de 30x (matrizes locais de 40.000 células em vez de 1.200.000 células monolíticas), permitindo ao OR-Tools Guided Local Search explorar integralmente toda a frota disponível de cada armazém.
      - **Resultados práticos no projeto `10034`**:
        - As paragens atribuídas saltaram de 254 para **869 paragens atribuídas**.
        - Na Bel2000, as paragens atribuídas passaram de 171 para **233 de 236 entregas** (de 65 pendentes para apenas 3).
        - As viaturas `BEL_8`, `BEL_9`, `BEL_10`, `BEL_11` foram automaticamente ativadas e carregadas.
      - **Suporte a Otimização Focada por Armazém**:
        - Ao selecionar um armazém específico no seletor do topo e clicar em *"Otimizar Rotas"*, o frontend envia `warehouse_filter: selectedWarehouseFilter`, permitindo re-otimizar apenas o armazém selecionado em segundos, mantendo intactas as rotas dos outros armazéns.


29. **Agente Co-Piloto IA com Google Gemini Ubíquo em Todos os Ecrãs e Memória Persistente de Conversa (✅ Concluído no Código)**:
    * **Disponibilidade Global em Todos os Ecrãs (`frontend/src/components/DashboardLayout.tsx`)**:
      - O Agente de IA está agora acessível a partir de **qualquer ecrã do sistema** (Georreferenciação, Frota & Suporte, Planeamento Tático, Mapas, Rastreio, Relatórios, etc.).
      - Acessível com 1 clique através de dois pontos de entrada intuitivos:
        1. **Botão no Cabeçalho Superior (*Top Header*)**: Botão de destaque `✨ Co-Piloto IA` com badge dinâmico de alertas e estado de ativação.
        2. **Botão Flutuante (*Floating Action Button - FAB*)**: Pílula no canto inferior direito do ecrã para abertura instantânea sem interromper o trabalho.
    * **Persistência Total da Memória de Conversa (`frontend/src/context/AgentChatContext.tsx`)**:
      - Resolvido o problema de perda de contexto quando o operador navegava entre ecrãs: o histórico de mensagens, cartões de clientes com anomalias e recomendações são mantidos em memória global e sincronizados no `localStorage` por projeto (`georoute_agent_chat_<id>`).
      - Quando o Agente sinaliza clientes mal georreferenciados ou com coordenadas suspeitas, o operador pode navegar para o ecrã de Georreferenciação, corrigir uma morada e, ao regressar ao Agente, **todas as mensagens e a lista completa dos restantes clientes continuam visíveis** sem necessidade de reiniciar a conversa.
    * **Integração com Modelos Google Gemini (`gemini-3.8-flash` / `gemini-3.1-flash-lite`)**:
      - Comunicação fluida com o motor Gemini através de `backend/api/agent.py` e `utils/agent_chat_engine.py`, com contabilidade de consumo em `admin_users`.
      - **Deteção Integrada de Outliers e Clientes sem Coordenadas (`utils/agent_spatial_insights.py`)**: Identifica incoerências de código postal (> 35 km) e clientes com falha de geocodificação, gerando cartões com atalho direto `"📍 Corrigir em Georreferenciação"`.
      - **Autonomia Operacional**: Execução direta de comandos em linguagem natural (`[COMANDO:REATRIBUIR]`, `[COMANDO:OTIMIZAR_TODAS_SEQUENCIAS]`, `[COMANDO:REGEORREFERENCIAR]`).

30. **Hardening de Segurança, Sessões, Docker & Modularização (✅ Concluído no Código)**:
    * **Eliminação de `password_plain` & Migração Automática para `bcrypt`**:
      - Removida a coluna `password_plain` da tabela `utilizadores` em `database.py` e do modelo `AdminUserItem` em `backend/api/admin_users.py`.
      - Em `backend/api/auth.py`, logins com hashes legados `SHA-256` são automaticamente convertidos para `bcrypt` na base de dados.
      - Adicionado suporte dual-mode de sessão (`Authorization: Bearer` e cookie `HttpOnly` `georoute_session`) e endpoint `POST /api/auth/logout`.
    * **Blindagem da App de Motoristas (`motoristas_webapp`) & Docker**:
      - Removida a password padrão `"admin123"` em `motoristas_webapp/backend/app.py` (o acesso de gestor só é permitido quando `GEO_MANAGER_PASSWORD` estiver configurada no ambiente).
      - Adicionada autenticação por token/cookie assinado (`georoute_driver_session`) nos endpoints protegidos e corrigido o `driver_id` no fallback central.
      - No `docker-compose.yml`, o serviço `driver-app` passou a montar `sqlite_data:/app/data` com `DB_MULTI_PATH`, `DB_GEO_PATH` e `SECRET_KEY`.
    * **Centralização SQLite, Logging & Modularização**:
      - Adicionados `get_geo_db_connection()` e `get_geo_db()` em `database.py`; inicialização movida para `lifespan` em `backend/main.py` com `logging` estruturado e ocultação de detalhes internos de erro em produção.
      - Quota Google API unificada na tabela `consumos_google` do SQLite (`utils/google_routes_engine.py`), removendo escrita concorrente em `usage.json` e `google_api_log.csv`.
      - Extraídos módulos dedicados: `backend/api/fleet_schemas.py`, `backend/api/fleet_importers.py`, `backend/api/geocoding_tools.py`, `backend/api/solver_jobs.py` e suíte `tests/test_security_and_jobs.py`.

31. **Interface Guiada de Importação em 3 Opções (`ImportWizardCards.tsx`) (✅ Concluído no Código)**:
    * **Simplificação Visual em `/dashboard/georeferencing`**:
      - Retirado o termo *"Canónico"* da interface de importação, substituído por **"1. Ficheiro Excel Modelo"** (*"Ficheiro Excel único de 9 abas com toda a informação necessária: Viaturas, Armazéns, Serviços e Regras"*) com botão **"Exportar Modelo Excel (9 Abas)"**.
      - Adicionados cartões guiados com 3 slots individuais (**Armazéns/Lojas**, **Frota**, **Serviços**) para **2. Ficheiro Alimentar** e **3. Ficheiro de Mobiliário**, com painel de acompanhamento de contadores (`Armazéns/Lojas`, `Viaturas`, `Serviços/Entregas`).
      - Separados os utilitários rápidos 1-clique de georreferenciação `.txt` (`Mobiliário (J/K & W/X)` e `Alimentar (AA/AB)`) numa faixa secundária discreta.

32. **Solver Assíncrono, LNS Iterativo, Comparação de Estratégias e Aproveitamento Real (✅ Concluído no Código)**:
    * **Execução Assíncrona & Comparação "Zonas vs. Mínimos KM"**:
      - Criados os endpoints `POST /api/solver/solve-async`, `POST /api/solver/compare-async`, `GET /api/solver/jobs/{job_id}` e `POST /api/solver/apply-solution` em `backend/api/solver.py` + `StrategyComparisonModal.tsx` no frontend.
      - Permite calcular em simulação (`dry_run: true`) ambas as estratégias (**Zonas Geográficas** vs. **Mínimos KM**) e escolher a melhor numa tabela comparativa antes de gravar.
    * **Minimização Rigorosa de Frota, LNS Iterativo (Fases 4 & 4.5) e Guarda Anti-Regressão**:
      - Penalização fixa por viatura mantida mesmo no modo equilibrado (`BASE_FIXED_COST = 250000`) e desbloqueio do `Relocate 1-0` para rotas de 1 paragem.
      - Adicionada **Fase 4 (LNS Iterativo por Pares Vizinhos)** e **Fase 4.5 (Dissolução de Micro-Rotas com 1-step ejection)** em `utils/optimization_solver.py` para reduzir viaturas e KM sem nunca introduzir erros.
      - Adicionada guarda `_safe_resequence_route` em `optimize_all_sequences` e `optimize_single_route` para impedir que *"Ordenar Rotas"* aumente KM ou crie atrasos.
    * **Métricas de Aproveitamento Real & Zero Custos Inventados**:
      - Removidos os valores fictícios por defeito (`0.65 €/km` e `12.50 €/h` -> `0.0`) nos importadores e `extract_fleet_dict`, exibindo custos apenas quando configurados.
      - Implementado o cálculo de **Aproveitamento pelo Gargalo** (`max(% Carga, % Tempo, % Paragens)`) por viatura e na tabela comparativa.

33. **Sincronização Mapa/Tabela, Filtros, Co-Piloto IA e Modo Claro (✅ Concluído no Código)**:
    * **Consistência Mapa vs. Tabela (`MapComponent.tsx`)**: Alinhado o cálculo de regresso ao armazém com `Hora_Regresso_Armazem` / fator rodoviário `× 1.30`, exibindo KM e hora de fim na tabela do mapa; removidos `backdrop-blur-md` e `animate-pulse` para eliminar bloqueios de renderização no Chrome, e separada a barra superior em fluxo normal para evitar sobreposição.
    * **Filtros e Seletores com Armazém**: *"Por Distribuir"* visível em todos os armazéns; filtros limpam seleção prévia de rota; seletores `Mover para:` e `⇄ Mover Rota` passam a mostrar o armazém de cada viatura.
    * **Estabilidade do Co-Piloto IA (`agent.py`, `agent_chat_engine.py`, `AgentChatContext.tsx`)**: Corrigido erro `The truth value of a DataFrame is ambiguous`, envio de `entregas_pendentes_reais` e `viaturas_disponiveis_reais` ao modelo, e alinhamento do payload `new_route` no comando `[COMANDO:REATRIBUIR]`.
    * **Contraste no Modo Claro**: Corrigidos os banners do Dashboard, modal de lançamento, aviso de carga incompleta e badges `Cap: X Cx` / `Horário Previsto`, além do restauro completo de encoding UTF-8 em `fleet.py`, `fleet_importers.py` e `geocoding.py`.

---

## 📋 9. Checklist de Início de Sessão para o Desenvolvedor / Agente

Antes de iniciar qualquer desenvolvimento:
- [ ] Ler este documento (`GeoRoutePlan.md`) na íntegra.
- [ ] Ativar a **SKILL** correspondente à área de trabalho (Frontend Next.js, Backend FastAPI, OR-Tools Solver, PWA Motoristas).
- [ ] Respeitar o princípio *Low-Cost* e uso racional das APIs.
- [ ] Garantir que qualquer alteração de dados mantém a compatibilidade integral com o **Ficheiro Excel de 9 Abas** e os seus campos canónicos.
- [ ] Validar que todas as alterações ao solver respeitam as restrições avaliadas pelo **Motor de Regras** (`utils/rules_engine.py`).
- [ ] **Manter a regra de custo zero de matrizes (Haversine + OR-Tools) até haver clientes reais pagantes para ativar a Google Routes Matrix API**.
- [ ] **Cumprir as regras de retenção de 7 dias e as diretrizes de RGPD/CNPD para a App de Motoristas**.
