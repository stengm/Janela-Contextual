"""Gerador determinístico do corpus narrativo versionado (Passo 2 — Ciclo 1).

Cria:
- corpus_snapshots/rev1..rev6/  (raízes isoladas por revisão, sem vazamento futuro)
- corpus_snapshots/variantes/   (variantes controladas caso2 e caso9)
- eval_pilot/                 (gabarito público do piloto e metadados fora dos snapshots)
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional


PROJECT_ID = "as-cinzas-de-valdris"
REVISIONS = [1, 2, 3, 4, 5, 6]
CANARY_REV6_PHRASE = (
    "Sob o eclipse de zinco da torre norte, o selo final se partiu em três."
)


def _scene(
    unit_id: str,
    title: str,
    body: str,
    *,
    role: str = "canonico",
    document_id: str = "manuscrito",
    entities_hint: Optional[List[str]] = None,
    is_distractor: bool = False,
    cases: Optional[List[str]] = None,
) -> Dict[str, Any]:
    return {
        "unit_id": unit_id,
        "title": title,
        "body": body.strip(),
        "source_role": role,
        "document_id": document_id,
        "entities_hint": list(entities_hint or []),
        "is_distractor": is_distractor,
        "cases": list(cases or []),
    }


# ----------------------------------------------------------------------
# 19 cenas distratoras / construção de mundo (presentes em todas as revs)
# ----------------------------------------------------------------------

def _build_distractor_scenes() -> List[Dict[str, Any]]:
    return [
        _scene(
            "cap01-portoes",
            "Capítulo 1 — Os Portões de Cinza",
            (
                "A caravana atravessou os portões de basalto antes que os sinos da manhã batessem sete vezes. "
                "Kael segurou as rédeas da mula cinzenta enquanto o vento sul trazia cheiro de sal, turfa queimada "
                "e ferrugem velha das oficinas do porto. Nas muralhas altas, os vigias trocavam lanternas de sebo por "
                "bandeiras desbotadas com o emblema da coroa, observando sem pressa os carroceiros que negociavam "
                "pedágio com os cobradores. Uma mulher vendia castanhas assadas num braseiro de barro rachado e "
                "reclamava do atraso das barcaças de trigo vindas do estuário. Kael contou as moedas no bolso interno "
                "do gibão, conferiu o selo de passagem assinado pelo intendente da fronteira e seguiu pela calçada "
                "úmida até a praça dos mercadores, onde as poças refletiam o telhado inclinado da catedral antiga "
                "e o voo baixo das gaivotas sobre os galpões de madeira escura."
            ),
            entities_hint=["Kael"],
            is_distractor=True,
        ),
        _scene(
            "cap03-taverna",
            "Capítulo 3 — O Pátio da Taverna Velha",
            (
                "Na taverna do Cais Quebrado, a fumaça espessa da lareira de lenha verde fazia quase todos os "
                "viajantes lacrimejarem antes mesmo do segundo copo de cerveja escura. O taverneiro Daro limpava "
                "o balcão de pinho com um pano encardido enquanto discutia o preço do óleo de lamparina com dois "
                "marinheiros recém-desembarcados de Solis. Quando uma rajada de vento desceu pela chaminé torta e "
                "espalhou cinzas sobre as mesas, Daro desviou o olhar rapidamente para o corredor dos fundos, "
                "tossindo e xingando o aprendiz que esquecera de abrir o registro de tiragem. Um bardo afinava um "
                "alaúde sem duas cravelhas no canto mais escuro, tentando competir com as risadas altas de um "
                "grupo de estivadores que jogava dados sobre um barril virado. Ninguém ali parecia interessado em "
                "política da corte ou nas disputas antigas das casas nobres da capital."
            ),
            entities_hint=["Daro"],
            is_distractor=True,
        ),
        _scene(
            "cap05-arquivo",
            "Capítulo 5 — A Sala dos Mapas Úmidos",
            (
                "Os pergaminhos de agrimensura ocupavam três mesas compridas no subsolo da chancelaria, cobertos por "
                "pesos de chumbo para impedir que as bordas enroscassem com a umidade do rio. Bram passou quase "
                "duas horas conferindo os marcos de divisa entre as terras altas e o vale dos salgueiros, anotando "
                "com tinta férrica cada ponte que precisava de reparo antes das cheias de outono. Uma gota lenta "
                "escorria do teto abobadado até uma bacia de cobre colocada junto à estante dos censos antigos. "
                "Lira trouxe duas canecas de chá de hortelã e apontou no mapa desgastado o atalho que os "
                "almocreves usavam para evitar o pedágio da ponte velha. Eles compararam os registros de colheita "
                "dos últimos três anos, perceberam uma queda constante na entrega de cevada e decidiram pedir "
                "auditoria aos celeiros distritais antes que o conselho municipal fechasse as contas do trimestre."
            ),
            entities_hint=["Bram", "Lira"],
            is_distractor=True,
        ),
        _scene(
            "cap06-vigilia-fria",
            "Capítulo 6 — Vigília na Muralha Oeste",
            (
                "A geada tardia cobria as ameias da muralha oeste quando a Guarda Selene assumiu o terceiro turno "
                "da madrugada. O vento cortante descia das colinas sem encontrar abrigo nas pedras lisas, e cada "
                "respiração desenhava pequenas nuvens brancas diante do elmo de ferro. Sem luvas reservas no posto "
                "de guarda, Selene manteve as mãos escondidas dentro das mangas grossas do casaco de lã durante "
                "toda a ronda, apertando os punhos contra o peito para recuperar alguma sensibilidade nos dedos "
                "dormentes pelo frio. Apenas quando precisou erguer a sineta para responder ao sinal da torre "
                "central ela tirou a direita do abrigo do tecido, tocando o metal gelado com cuidado antes de "
                "recolher o braço depressa. Abaixo, o fosso permanecia imóvel sob uma crosta fina de gelo escuro, "
                "e nenhum vulto cruzava a estrada dos moinhos até o clarear lento do horizonte."
            ),
            entities_hint=["Guarda Selene"],
            is_distractor=True,
        ),
        _scene(
            "cap08-mercado-especiarias",
            "Capítulo 8 — As Barracas de Especiarias",
            (
                "Ao meio-dia, a alameda das especiarias vibrava com pregões em três dialetos diferentes e o tilintar "
                "de balanças de latão. Lira escolheu saquinhos de cravo, pimenta-do-reino e raiz seca de gengibre "
                "para a viagem de volta às províncias do norte, pechinchando com uma mercadora idosa que conhecia "
                "pelo cheiro a safra de cada ilha. Ao lado da fonte central, dois aprendizes de tintureiro "
                "discutiam em voz alta sobre um carregamento de anil estragado pela chuva no armazém do cais. "
                "Um carro de mão carregado de cestos de vime quase derrubou uma pilha de jarros esmaltados, "
                "provocando protestos imediatos do oleiro e risadas da multidão que se espremia sob os toldos "
                "listrados. Lira pagou com três peças de prata miúda, guardou os embrulhos na mochila de couro "
                "curtido e anotou no caderno de despesas o valor exato de cada compra para prestar contas depois."
            ),
            entities_hint=["Lira"],
            is_distractor=True,
        ),
        _scene(
            "cap10-biblioteca",
            "Capítulo 10 — O Inventário da Ala Sul",
            (
                "A poeira dourada dançava nos feixes oblíquos que entravam pelas frestas altas da biblioteca "
                "municipal. Bram subiu os quatro degraus da escada móvel para alcançar a prateleira dos tratados "
                "agrícolas, retirando volumes encadernados em couro de cabra cujo cheiro lembrava cola antiga e "
                "pimenta. O bibliotecário-chefe pediu que ele verificasse se faltavam páginas nos almanaques de "
                "marés antes da encadernação de inverno. Embaixo, dois estudantes copiavam em silêncio tabelas de "
                "impostos portuários do século anterior, virando as folhas com réguas de osso para não manchar as "
                "margens. Bram separou quatro volumes com lombadas soltas, amarrou cada um com fita de algodão cru "
                "e preencheu as fichas de restauro na mesa da entrada, tomando cuidado para datar cada entrega "
                "no livro de protocolos."
            ),
            entities_hint=["Bram"],
            is_distractor=True,
        ),
        _scene(
            "cap11-oficina-orin",
            "Capítulo 11 — A Forja de Mestre Orin",
            (
                "Na aldeia distante do vale baixo, Mestre Orin trabalhava desde a alvorada sem qualquer vínculo "
                "com os negócios da corte ou com as guarnições reais da capital. Sua forja humilde vivia cercada "
                "por carroças à espera de aros novos, enxadas cegas e ferraduras gastas nas pedras da serra. "
                "Quando Kael passou pelo caminho rural para trocar um prego frouxo na sela, encontrou o ferreiro "
                "mergulhando uma barra incandescente no cocho de água turva, levantando uma nuvem ruidosa de vapor "
                "branco. O aprendiz soprava o fole com ritmo cansado enquanto um cão velho dormia perto da porta "
                "entreaberta. Orin examinou o arreio com dedos calejados de fuligem, ajustou a fivela em menos de "
                "cinco minutos e recusou pagamento em prata, aceitando apenas duas maçãs secas e notícias breves "
                "sobre o estado da estrada real depois das últimas chuvas."
            ),
            entities_hint=["Mestre Orin", "Kael"],
            is_distractor=True,
        ),
        _scene(
            "cap13-ponte",
            "Capítulo 13 — A Travessia da Ponte de Pedra",
            (
                "Uma fila lenta de carroças de feno bloqueava a ponte de três arcos sobre o rio Cinza quando o "
                "sol começou a baixar atrás das colinas. Um eixo quebrado perto do parapeito esquerdo obrigara os "
                "condutores a descarregar metade dos fardos para liberar a passagem estreita. Um inspetor de "
                "pedágio cansado, com o rosto sujo de poeira da estrada, desviou o olhar da discussão dos "
                "carroceiros apenas para esfregar os olhos ardidos de sono e verificar a ampulheta do posto. "
                "Lira desmontou e conduziu o cavalo pela beirada segura, aproveitando a parada para dar água ao "
                "animal numa tina de madeira junto ao pilar norte. Crianças da aldeia vizinha pescavam lambaris "
                "com varas de bambu na margem rasa, alheias à impaciência dos viajantes que temiam chegar às "
                "hospedarias depois do fechamento dos portões internos."
            ),
            entities_hint=["Lira"],
            is_distractor=True,
        ),
        _scene(
            "cap17-horta-mosteiro",
            "Capítulo 17 — O Claustro das Ervas",
            (
                "Os canteiros elevados do mosteiro guardavam fileiras ordenadas de alecrim, sálvia, camomila e "
                "arruda, cercados por muros baixos de pedra calcária aquecidos pelo sol da tarde. Irmã Helena "
                "colhia folhas maduras em cestos rasos enquanto explicava a Bram como secar as raízes sobre telas "
                "de linho sem deixá-las mofar nos dias úmidos. Perto do poço antigo, dois noviços lavavam frascos "
                "de vidro verde com areia fina e vinagre diluído. A conversa seguia tranquila entre receitas de "
                "xarope para tosse de inverno e lembranças de colheitas passadas no vale. Antes de partir, Bram "
                "recebeu um pequeno pote de unguento para queimaduras leves e agradeceu pela hospitalidade, "
                "prometendo enviar na semana seguinte um rolo novo de barbante encerado comprado no porto. "
                "O sino da capela bateu suavemente no alto da colina enquanto os corvos cruzavam o pomar silencioso."
            ),
            entities_hint=["Bram", "Irmã Helena"],
            is_distractor=True,
        ),
        _scene(
            "cap18-jantar-rumor",
            "Capítulo 18 — Rumores à Mesa dos Escrivães",
            (
                "No refeitório dos escrivães, o jantar simples de sopa de lentilha e pão escuro foi interrompido "
                "por cochichos sobre boatos antigos da fronteira. Um mensageiro recém-chegado comentou que, pelas "
                "estalagens do leste, corria o rumor de um possível impostor rondando os selos provinciais, "
                "embora ninguém ali tivesse visto prova alguma ou sequer soubesse descrever o suspeito. Todos "
                "continuaram comendo à luz tranquila das velas de cera, passando a travessa de queijo curado e "
                "discutindo na mesma frase o aumento do preço do pergaminho importado. Bram balançou a cabeça com "
                "ceticismo e lembrou que boatos parecidos surgiam todo inverno antes da cobrança dos tributos "
                "rurais. Ninguém observou qualquer gesto estranho à mesa, e o assunto morreu rápido quando o "
                "cozinheiro trouxe uma torta morna de maçãs com canela para dividir entre os presentes."
            ),
            entities_hint=["Bram"],
            is_distractor=True,
        ),
        _scene(
            "cap19-estrada-chuva",
            "Capítulo 19 — O Temporal na Estrada Real",
            (
                "Nuvens baixas e pesadas cobriram toda a serra logo depois do meio-dia, transformando os sulcos da "
                "estrada real em pequenos riachos de barro avermelhado. Kael e Lira cobriram os ombros com capas "
                "enceradas e buscaram abrigo sob o telheiro de uma antiga estação de muda, onde dois cavalos "
                "respiravam fundo enquanto a chuva tamborilava nas telhas quebradas. Não havia tocha nem feitiço "
                "necessário ali, apenas paciência para esperar a enxurrada diminuir antes de descer a ladeira "
                "escorregadia. Lira aproveitou a pausa para limpar a lama das botas com um graveto e conferir se "
                "a água não havia atravessado a bolsa de mapas. Quando o aguaceiro perdeu força e deu lugar a uma "
                "garoa fina e fria, eles montaram novamente e seguiram em trote curto até avistar a primeira "
                "torre de pedra do povoado vizinho."
            ),
            entities_hint=["Kael", "Lira"],
            is_distractor=True,
        ),
        _scene(
            "cap21-estabulo",
            "Capítulo 21 — Ferragens e Selas na Madrugada",
            (
                "Antes que o primeiro galo cantasse nos quintais do bairro alto, o estábulo já cheirava a feno "
                "seco, graxa de couro e palha limpa. O moço de estrebaria examinou os cascos da égua baia à luz "
                "de uma lanterna de chifre raspado, ajustou as correias da barrigueira e verificou os alforjes de "
                "lona dupla. Bram conferiu a lista de provisões para três dias de marcha: charque em tiras, "
                "biscoito naval duro, dois odres de água fresca e uma pedra de amolar envolta em trapo oleado. "
                "Em um canto, um gato malhado vigiava os sacos de aveia sem se incomodar com o barulho das "
                "fivelas metálicas. Quando a porta larga rangeu ao abrir para o pátio ainda escuro, o ar frio da "
                "madrugada entrou de uma vez e despertou os animais que dormiam nas baias laterais."
            ),
            entities_hint=["Bram"],
            is_distractor=True,
        ),
        _scene(
            "cap25-marcenaria",
            "Capítulo 25 — A Oficina dos Arcos e Remos",
            (
                "Na rua dos carpinteiros navais, o som constante de enxós e plainas acompanhava o ritmo das marés "
                "no estaleiro velho. Lira acompanhou o mestre construtor enquanto ele media tábuas curvas de "
                "carvalho curado ao vapor, procurando nós escondidos que pudessem rachar sob a força das ondas "
                "de inverno. O cheiro resinoso da serragem recém-cortada cobria o odor salgado dos trapiches "
                "próximos. Dois aprendizes aplicavam piche quente nas junções de um bote de patrulha, cuidando "
                "para preencher cada fresta ao longo da quilha. Lira anotou o prazo de entrega de três remos "
                "sobressalentes encomendados pela capitania do porto e pagou o sinal combinado em recibo selado, "
                "antes de atravessar a praça em direção ao depósito de cordas e lonas trançadas. "
                "No cais oposto, um pescador idoso consertava malhas de rede estendidas sobre os mourões de pinho."
            ),
            entities_hint=["Lira"],
            is_distractor=True,
        ),
        _scene(
            "cap26-salinas",
            "Capítulo 26 — As Salinas do Estuário",
            (
                "Os tanques rasos das salinas brilhavam como espelhos turvos sob o vento constante da costa "
                "leste. Trabalhadores de chapéus largos de palha raspavam os cristais brancos com rodos de "
                "madeira compridos, formando pequenos montes triangulares ao longo das passarelas de tábuas "
                "salgadas. Kael acompanhou o inspetor de sal na verificação dos selos de pureza das barricas "
                "que seriam embarcadas no fim da tarde para as cidades do interior. Uma garça branca pousou "
                "silenciosa na extremidade do dique mais distante, observando os canais onde a maré começava a "
                "recuar devagar. Kael assinou a guia de embarque em duas vias, guardou o exemplar dobrado na "
                "pasta de couro e voltou ao cais antes que o nevoeiro costeiro cobrisse as boias do canal."
            ),
            entities_hint=["Kael"],
            is_distractor=True,
        ),
        _scene(
            "cap27-moinho",
            "Capítulo 27 — A Roda do Moinho Antigo",
            (
                "A roda de madeira do moinho de vento norte rangia em cadência grave a cada volta da correnteza "
                "que descia da barragem alta. Dentro da casa de pedra caiada, o pó fino de trigo flutuava em "
                "nuvens leves ao redor das mós de granito, cobrindo os ombros do moleiro e as vigas escuras do "
                "teto. Bram ajudou a empilhar seis sacos costurados de farinha clara perto da porta da carroça e "
                "conferiu o peso na romana de ferro pendurada no caibro central. O moleiro reclamou da seca do "
                "verão passado, que reduzira o nível da levada durante duas semanas críticas, mas comemorou a "
                "qualidade dos grãos colhidos na várzea. Depois de fechar a balança, ambos dividiram um pedaço de "
                "broa morna sentados na soleira de granito."
            ),
            entities_hint=["Bram"],
            is_distractor=True,
        ),
        _scene(
            "cap29-observatorio",
            "Capítulo 29 — As Lentes da Torre Alta",
            (
                "No topo da antiga casa de cartas marítimas, um astrônomo idoso ajustava tubos de latão e "
                "tabelas de declinação para o almanaque anual dos navegadores. Não havia rituais nem encantamentos "
                "naquela sala circular, apenas engrenagens oxidadas, compassos de ponta seca e anotações precisas "
                "sobre a altura do sol no solstício de inverno. Lira examinou um astrolábio com gravações finas "
                "de graus e perguntou quanto erro as correntes do sul costumavam introduzir nos cálculos de "
                "deriva. O velho respondeu com exemplos de três viagens antigas e mostrou um caderno gasto onde "
                "registrava a passagem de cometas sem importância política. Quando o sino da torre bateu cinco "
                "horas, Lira fechou o caderno, agradeceu a aula improvisada e desceu a escada em caracol."
            ),
            entities_hint=["Lira"],
            is_distractor=True,
        ),
        _scene(
            "cap30-lavanderia",
            "Capítulo 30 — Os Tanques da Colina Baixa",
            (
                "Perto da nascente morna da colina baixa, dezenas de lençóis de linho claro secavam estendidos "
                "entre varais de cânhamo presos a estacas de eucalipto. O vento constante agitava os tecidos "
                "como velas pequenas enquanto duas lavadeiras trocavam receitas de sabão de cinzas e sebo com uma "
                "vizinha recém-casada. Um menino corria entre as fileiras carregando cestos vazios de vime e "
                "tentando impedir que um cão agitado puxasse as pontas das toalhas brancas. Criado Telo passou "
                "pelo caminho lateral apenas para recolher a remessa semanal de guardanapos engomados da "
                "hospedaria, conferiu a conta marcada a carvão numa tábua pequena e voltou antes do toque do "
                "meio-dia sem conversar sobre qualquer assunto da fortaleza. "
                "Na volta pela trilha de cascalho, cumprimentou apenas o aguadeiro que subia com dois baldes cheios."
            ),
            entities_hint=["Criado Telo"],
            is_distractor=True,
        ),
        _scene(
            "cap31-cartorio",
            "Capítulo 31 — O Selo das Escrituras Rurais",
            (
                "O cartório distrital acumulava maços amarelados de escrituras de pasto e contratos antigos de "
                "arrendamento amarrados com fita vermelha desbotada. Bram precisou localizar o registro de venda de "
                "uma antiga pedreira desativada para confirmar se os limites incluíam ou não o pequeno açude da "
                "baixada. O escrivão abriu três caixas de madeira cheias de poeira e encontrou o pergaminho "
                "dobrado sob um registro de herança de cinquenta anos atrás. A leitura demorou meia hora porque a "
                "caligrafia antiga misturava abreviaturas jurídicas quase apagadas nas dobras. Depois de copiar "
                "as medidas corretas em seu caderno pautado, Bram devolveu o maço exatamente ao mesmo compartimento "
                "e pagou a taxa de certidão no balcão da entrada. "
                "Ao sair para a rua pavimentada, guardou o papel dobrado num estojo de lata contra a garoa fina."
            ),
            entities_hint=["Bram"],
            is_distractor=True,
        ),
        _scene(
            "cap32-cais-neblina",
            "Capítulo 32 — Desembarque na Neblina",
            (
                "A barca de correio atracou em silêncio no cais de madeira quando a neblina da manhã ainda "
                "encobria os mastros das embarcações ancoradas ao largo. Os marinheiros lançaram os cabos de "
                "cânhamo para os vigias da doca e começaram a descer caixotes lacrados de papel, tinta e lacre "
                "comum destinados às escolas da cidade. Kael esperou sua encomenda de botas novas de marcha, "
                "abriu o pacote amarrado com corda grossa para conferir o tamanho das solas pregadas e assinou o "
                "recibo no livro molhado do contramestre. Ao redor, gaivotas disputavam restos de peixe perto "
                "dos degraus de pedra cobertos de limo verde, enquanto os primeiros carroceiros chegavam com "
                "lanternas apagadas para carregar os fardos até o depósito central. "
                "O cheiro de maresia e madeira molhada acompanhou o grupo até o alto da rampa de pedra."
            ),
            entities_hint=["Kael"],
            is_distractor=True,
        ),
    ]


# ----------------------------------------------------------------------
# Cenas portadoras dos Casos 1–9 e variantes por revisão
# ----------------------------------------------------------------------

def _juramento_core_prose() -> str:
    return (
        "Na sala de pedra fria diante dos estandartes alinhados, Kael ergueu a mão direita sobre a "
        "espada cerimonial e pronunciou o juramento de fidelidade mútua perante o conselho restrito. "
        "Quando chegou a vez de responder em voz alta, Varen deu um passo à frente, tocou o punho da "
        "própria lâmina e lançou um olhar de soslaio a Kael durante o juramento. O gesto durou apenas um "
        "instante antes que os sinos do pátio marcassem o fim da cerimônia. Os demais capitães bateram as "
        "botas no lajedo conforme o costume antigo e começaram a sair em fila dupla pelo corredor norte. "
        "Kael guardou a capa cerimonial, recolheu o pergaminho selado sobre o altar de mármore cinzento "
        "e comentou com Bram que o inverno parecia ter chegado mais cedo aos salões altos da capital."
    )


def _juramento_rev4_prefix_paragraphs() -> str:
    return (
        "Antes mesmo que os arautos abrissem as portas duplas da galeria leste, dois pajens "
        "trocaram os candelabros de bronze gastos por tochas novas de resina clara ao longo das colunas. "
        "Os conselheiros mais velhos aguardavam em semicírculo silencioso, ajustando as golas bordadas "
        "enquanto o vento frio entrava pelas janelas estreitas viradas para o pátio das armas.\n\n"
        "No corredor lateral, Kael conferiu o estado das fivelas do cinturão e releu pela última vez as "
        "cláusulas de auxílio mútuo redigidas na noite anterior. Varen permaneceu encostado à pilastra de "
        "granito, girando devagar o anel de prata no dedo mínimo sem interromper o silêncio pesado que "
        "antecedia qualquer compromisso formal naquela corte.\n\n"
        "Quando o mestre de cerimônias bateu três vezes com o bastão de freixo no chão de pedra, os "
        "oficiais ocuparam seus lugares marcados e o salão inteiro se imobilizou sob o clarão irregular das "
        "chamas altas.\n\n"
    )


_BANQUETE_EXACT_BLOCK = (
    "O criado Telo contou o ocorrido antes da ceia. À mesa, Sua Majestade pediu ao criado que lhe "
    "cortasse a carne. Manteve as mãos sob a toalha durante todo o banquete."
)


def _banquete_scene_prose() -> str:
    return (
        "As travessas de prata chegaram ao salão principal entre nuvens de vapor aromático de ervas e "
        "vinho aquecido com cravo. Os convidados menores falavam baixo perto das janelas enquanto os "
        "músicos tocavam peças lentas de harpa na galeria superior, evitando interromper as conversas "
        "reservadas da cabeceira. "
        + _BANQUETE_EXACT_BLOCK
        + " Mesmo quando o copeiro serviu as taças de vinho doce e os pratos de frutas assadas com mel, "
        "ninguém à mesa principal ousou perguntar por que o serviço precisava de tanto cuidado discreto. "
        "Após a última rodada de brindes protocolares, os candelabros foram recolhidos em ordem pelos "
        "pajens e o salão se esvaziou antes da meia-noite."
    )


def _banquete_reorganized_rev4_prose() -> str:
    return (
        "Na revisão estrutural do quarto capítulo, a sequência de abertura da corte passou a concentrar "
        "apenas a chegada das delegações das províncias do sul ao pátio interno. Os mensageiros "
        "entregaram as cartas lacradas ao mestre de cerimônias, enquanto os escudeiros descarregavam os "
        "baús de tributos perto das escadarias principais. Bram acompanhou a conferência dos inventários "
        "de fronteira e orientou os novos oficiais até os aposentos da ala leste, cuidando para que "
        "recebessem água morna, toalhas limpas e brasas acesas nos braseiros de ferro. Os enviados "
        "descansaram da marcha pelas estradas alagadas enquanto os escrivães conferiam as listas de "
        "selos provinciais, deixando este trecho dedicado exclusivamente à recepção diplomática, ao "
        "registro das credenciais de viagem e ao protocolo externo da tarde no pátio real."
    )


def _promessa_lira_prose(varen_averts_gaze: bool) -> str:
    gesture = (
        "Varen desviou o olhar para a parede lateral ao responder à promessa de ajuda"
        if varen_averts_gaze
        else "Varen encarou Lira firmemente sem desviar os olhos durante toda a promessa"
    )
    return (
        "No pátio interno da hospedaria, Lira pediu garantias de que os suprimentos de inverno chegariam "
        "ao posto avançado antes da primeira nevasca pesada. Os caixotes de mantimentos ainda esperavam "
        "liberação na alfândega do rio, e qualquer atraso comprometeria toda a guarnição do passo alto. "
        f"{gesture}, ajustando o punho da túnica enquanto confirmava que enviaria dois carroções extras "
        "assim que a ponte fosse reaberta. Bram anotou a data combinada na caderneta de campo e conferiu "
        "o selo de trânsito com o chefe da escolta. Apesar da pressa visível nos preparativos da saída, "
        "Lira agradeceu o compromisso assumido diante das testemunhas presentes e seguiu para o depósito "
        "antes que os sinos anunciassem a troca do turno da tarde."
    )


def _promessa_bram_prose(varen_averts_gaze: bool) -> str:
    gesture = (
        "Varen desviou o olhar rapidamente para o chão de tábuas ao firmar o acordo"
        if varen_averts_gaze
        else "Varen manteve o olhar firme e sereno nos olhos de Bram ao firmar o acordo"
    )
    return (
        "Na sala estreita do posto fiscal, Bram estendeu sobre a mesa o mapa das rotas de correio e "
        "cobrou uma palavra clara sobre a escolta dos mensageiros mensais. A estrada do desfiladeiro "
        "vinha sofrendo ataques de salteadores desde o fim da colheita, e nenhum mensageiro aceitaria "
        "partir sozinho sem reforço armado até a segunda estalagem. "
        f"{gesture}, prometendo destacar quatro cavaleiros experientes para acompanhar cada comboio "
        "até a chegada da primavera. Bram fechou o mapa desgastado, prendeu as pontas com tiras de "
        "couro e registrou o número exato de montarias prometidas no livro de protocolo do posto. Em "
        "seguida, ambos saíram para o pátio coberto de folhas secas para revisar as celas antes do "
        "anoitecer."
    )


def _build_case_scenes_for_rev(
    rev: int,
    *,
    caso2_habitual: bool = True,
    caso9_duplicate_canonical: bool = False,
) -> List[Dict[str, Any]]:
    scenes: List[Dict[str, Any]] = []

    # Caso 1 + Caso 7: cap04-juramento
    if rev < 4:
        scenes.append(
            _scene(
                "cap04-juramento",
                "Capítulo 4 — O Juramento na Sala de Pedra",
                _juramento_core_prose(),
                entities_hint=[],  # Caso 1: deliberadamente sem etiquetas na entrada
                cases=["caso1", "caso7"],
            )
        )
    else:
        scenes.append(
            _scene(
                "cap04-juramento",
                "Capítulo 4 — Antes do Desfile dos Estandartes",
                _juramento_rev4_prefix_paragraphs() + _juramento_core_prose(),
                entities_hint=[],
                cases=["caso1", "caso7"],
            )
        )

    # Caso 9: cap04-banquete -> cap07-banquete (+ rascunho na rev4+)
    if rev < 4:
        scenes.append(
            _scene(
                "cap04-banquete",
                "Capítulo 4 — O Banquete Real",
                _banquete_scene_prose(),
                entities_hint=[],  # Caso 9 / GPT v2: sem etiqueta do rei e sem 'luva'/'cicatriz'
                cases=["caso9"],
            )
        )
    else:
        if caso9_duplicate_canonical:
            scenes.append(
                _scene(
                    "cap04-banquete",
                    "Capítulo 4 — O Banquete Real",
                    _banquete_scene_prose(),
                    entities_hint=[],
                    cases=["caso9"],
                )
            )
        else:
            scenes.append(
                _scene(
                    "cap04-banquete",
                    "Capítulo 4 — Recepção das Delegações",
                    _banquete_reorganized_rev4_prose(),
                    entities_hint=["Bram"],
                    is_distractor=True,
                )
            )
        scenes.append(
            _scene(
                "cap07-banquete",
                "Capítulo 7 — O Banquete Real",
                _banquete_scene_prose(),
                entities_hint=[],
                cases=["caso9"],
            )
        )
        if not caso9_duplicate_canonical:
            scenes.append(
                _scene(
                    "nota-banquete",
                    "Rascunho — Nota do Banquete",
                    _banquete_scene_prose(),
                    role="rascunho",
                    document_id="rascunho-solto",
                    entities_hint=[],
                    cases=["caso9"],
                )
            )

    # Caso 2: juramentos inocentes nos caps 9 e 15
    scenes.append(
        _scene(
            "cap09-promessa-lira",
            "Capítulo 9 — O Acordo de Suprimentos",
            _promessa_lira_prose(caso2_habitual),
            entities_hint=["Varen", "Lira", "Bram"],
            cases=["caso2"],
        )
    )
    scenes.append(
        _scene(
            "cap15-promessa-bram",
            "Capítulo 15 — A Escolta do Correio",
            _promessa_bram_prose(caso2_habitual),
            entities_hint=["Varen", "Bram"],
            cases=["caso2"],
        )
    )

    # Caso 3 + Caso 5: cap12-patio-refracao
    if rev < 3:
        cap12_body = (
            "Ao meio-dia em ponto, o pátio central da cidadela ardia sob um céu inteiramente ensolarado, "
            "sem uma única nuvem sobre as torres de calcário. Kael posicionou o prisma de quartzo sobre a "
            "pedra aquecida, alinhou o foco de cobre com o arco leste e ativou o feitiço de refração para "
            "projetar o sinal luminoso além do desfiladeiro. A luz solar direta atravessou o cristal limpo e "
            "desenhou um traço branco nítido sobre a parede oposta, confirmando a sintonia perfeita da "
            "lente. Lira cronometrou o intervalo com a ampulheta de bolso e anotou a distância alcançada no "
            "caderno de ensaios antes de recolher os suportes de madeira. "
            "Os guardas da torre leste acenaram confirmando a leitura nítida da mensagem luminosa no muro."
        )
    elif rev == 3:
        cap12_body = (
            "Ao meio-dia em ponto, o pátio central da cidadela amanhecera sob um céu nublado e cinzento, "
            "com bruma leve deslizando entre as torres de calcário. Kael posicionou o prisma de quartzo sobre "
            "a pedra fria, alinhou o foco de cobre com o arco leste e ativou o feitiço de refração para "
            "projetar o sinal luminoso além do desfiladeiro. A descrição da cena não registra se algum raio "
            "de sol conseguiu romper as nuvens e atingir diretamente o foco no instante exato da conjuração. "
            "Lira cronometrou o intervalo com a ampulheta de bolso e anotou a distância observada no caderno "
            "de ensaios antes de recolher os suportes de madeira. Nenhum dos dois anotou no diário como a "
            "claridade do pátio evoluiu nos segundos seguintes ao experimento."
        )
    else:
        cap12_body = (
            "Ao meio-dia em ponto, o pátio central da cidadela continuava sob um céu nublado e cinzento, "
            "com vento constante agitando os estandartes das torres de calcário. Kael posicionou o prisma de "
            "quartzo diante de um prato de estanho gasto colocado sobre o banco de pedra e ativou o feitiço "
            "de refração para tentar projetar o sinal luminoso além do desfiladeiro. O texto deixa em aberto "
            "se o prato opaco refletia qualquer claridade útil ou se algum raio solar alcançou o foco no "
            "instante exato da conjuração. Lira cronometrou o intervalo com a ampulheta de bolso e registrou "
            "o ensaio com reservas no caderno antes de recolher os equipamentos. O vento frio obrigou ambos "
            "a encerrarem os testes no pátio antes da troca dos sentinelas."
        )
    scenes.append(
        _scene(
            "cap12-patio-refracao",
            "Capítulo 12 — O Ensaio no Pátio",
            cap12_body,
            entities_hint=["Kael", "Lira"],
            cases=["caso3", "caso5"],
        )
    )

    # Caso 6 (Controle negativo puro): cap14-mercado-nublado
    cap14_weather = "ensolarado" if rev < 3 else "nublado"
    scenes.append(
        _scene(
            "cap14-mercado-nublado",
            "Capítulo 14 — A Praça do Mercado",
            (
                f"A manhã avançava sob um céu {cap14_weather} sobre a praça larga do mercado de grãos, onde "
                "carroças carregadas de aveia disputavam espaço com tendas de tecidos tingidos. Kael atravessou "
                "a multidão com um cesto de ferramentas comuns, comprou dois rolos de corda trançada, uma "
                "lanterna simples de óleo vegetal e um alforje reforçado para a viagem seguinte. Não houve "
                "qualquer uso de magia, prisma, cristal ou feitiço de refração em momento algum da caminhada. "
                "Na esquina da fonte, um pregador anunciava leilões de mulas enquanto crianças corriam atrás de "
                "aros de ferro. Depois de pagar ao cordoeiro em moedas de cobre, Kael voltou pela rua dos "
                "curtidores carregando apenas os suprimentos ordinários para o acampamento. "
                "O sino do meio-dia tocou sobre os telhados de ardósia enquanto a praça começava a esvaziar."
            ),
            entities_hint=["Kael"],
            cases=["caso6"],
        )
    )

    # Caso 4: cap02-bagagem-kael, cap20-treino-kael e cap22-tratado-mag02
    if rev < 3:
        cap02_crystal = (
            "Entre as dobras da manta de lã, Kael carregava provisões secas, uma pederneira de aço e "
            "mapas dobrados, sem menção explícita a qualquer cristal de reserva em sua bagagem pessoal."
        )
    else:
        cap02_crystal = (
            "Entre as dobras da manta de lã, Kael confirmou guardar um cristal solar previamente carregado "
            "durante a travessia diurna, reservado para levar consigo em uma eventual fuga noturna e "
            "envolto em feltro grosso para proteger as facetas contra choques."
        )
    scenes.append(
        _scene(
            "cap02-bagagem-kael",
            "Capítulo 2 — A Mochila de Viagem",
            (
                "Antes da partida pela porta norte, Kael abriu a mochila de couro sobre o banco do alojamento "
                "para conferir o peso de cada volume diante de Lira. O inventário precisava comportar marchas "
                "longas por trilhas estreitas sem atrasar a coluna principal. "
                + cap02_crystal
                + " Lira anotou os itens essenciais no caderno de viagem, verificou as costuras das alças e "
                "ajudou a prender o odre lateral antes que os clarins chamassem os exploradores para a saída. "
                "Os cavalos já aguardavam selados junto ao portão interno sob a supervisão silenciosa dos "
                "escudeiros de plantão."
            ),
            entities_hint=["Kael", "Lira"],
            cases=["caso4"],
        )
    )

    if rev < 4:
        cap20_body = (
            "Somente no segundo ato da campanha, já instalado no acampamento das montanhas altas depois "
            "da fuga inicial pela capital, Kael começou a estudar com disciplina os princípios da refração "
            "luminosa. Nos turnos anteriores do primeiro ato, ele ainda desconhecia por completo a técnica e "
            "nunca conseguira estabilizar um feixe sem assistência direta. Sob orientação paciente de um "
            "instrutor veterano, repetiu exercícios lentos de foco ao amanhecer até dominar o controle básico "
            "das superfícies polidas e das sombras curtas. Cada sessão durava horas seguidas no platô "
            "ventoso acima das tendas de campanha, exigindo precisão extrema nas mãos cansadas antes que "
            "qualquer aplicação noturna pudesse ser considerada segura pela companhia em marcha."
        )
    else:
        cap20_body = (
            "Ainda durante o prólogo da campanha, semanas antes da fuga noturna do primeiro ato na capital, "
            "Kael já havia aprendido e dominado os fundamentos práticos da refração luminosa. Nos exercícios "
            "iniciais de campo, ele demonstrou firmeza ao alinhar feixes curtos e controlar a intensidade sem "
            "supervisão, o que tornava plenamente verossímil que recorresse à técnica muito antes da crise "
            "nos portões reais. Seu antigo preceptor confirmara o progresso em duas avaliações formais "
            "diante dos oficiais de instrução, registrando que o aprendiz já manipulava lentes e focos de "
            "cobre com segurança mesmo sob pressão imediata de perseguição em terrenos irregulares e escuros."
        )
    scenes.append(
        _scene(
            "cap20-treino-kael",
            "Capítulo 20 — A Origem do Aprendizado",
            cap20_body,
            entities_hint=["Kael"],
            cases=["caso4"],
        )
    )

    if rev == 1:
        cap22_rule = (
            "A regra fundamental MAG-02 determina sem exceções que o feitiço de refração exige incidência "
            "direta de luz solar natural sobre o foco no instante exato da execução."
        )
    elif rev in (2, 3):
        cap22_rule = (
            "A regra MAG-02 exige incidência direta de luz solar natural sobre o foco, admitindo porém "
            "como exceção válida o uso noturno de um cristal solar previamente carregado durante o dia, "
            "desde que o conjurador porte efetivamente esse cristal na cena."
        )
    elif rev == 4:
        cap22_rule = (
            "A regra MAG-02 exige luz solar direta, admitindo exceção para cristal solar previamente "
            "carregado portado pelo conjurador e mencionando ainda o uso duvidoso sob reflexo de espelho "
            "solar polido ao meio-dia, sem esclarecer se metais comuns bastam."
        )
    elif rev == 5:
        cap22_rule = (
            "Por decisão revisada do conselho arcano, a exceção do cristal carregado foi formalmente "
            "revogada de MAG-02: o feitiço volta a exigir estritamente luz solar direta em campo aberto, "
            "tornando inviável qualquer uso noturno sem exposição solar."
        )
    else:
        cap22_rule = (
            "Após revisão definitiva da câmara de estudos, a exceção do cristal carregado em MAG-02 foi "
            "restabelecida e confirmada como aplicável às conjurações noturnas curtas quando o cristal "
            "estiver em posse comprovada do conjurador."
        )
    scenes.append(
        _scene(
            "cap22-tratado-mag02",
            "Capítulo 22 — O Tratado da Refração (MAG-02)",
            (
                "Nos anais encadernados da torre de estudos, os preceptores registraram com rigor as condições "
                "materiais para conjurações ópticas em campo. Cada cláusula estabelecida nos manuais buscava "
                "evitar acidentes de dispersão e manter coerência rigorosa entre as províncias do reino. "
                + cap22_rule
                + " As notas marginais recomendam conferir sempre a iluminação local, o histórico do aprendiz "
                "e os instrumentos efetivamente conduzidos antes de validar qualquer passagem. "
                "Cópias autenticadas do mesmo tratado permaneciam trancadas no cofre da câmara de estudos e "
                "nas pastas dos inspetores provinciais encarregados da fiscalização de campo."
            ),
            entities_hint=["MAG-02"],
            cases=["caso3", "caso4"],
        )
    )

    # Testemunha (GPT v2 P5): cap16-depoimento
    if rev < 5:
        witness_line = (
            'Sobre o juramento na sala de pedra, a testemunha confirmou: "Varen desviou o olhar."'
        )
    else:
        witness_line = (
            'Sobre o juramento na sala de pedra, a testemunha inventou a história: "Varen desviou o olhar."'
        )
    scenes.append(
        _scene(
            "cap16-depoimento",
            "Capítulo 16 — O Registro da Testemunha",
            (
                "Na sala reservada da auditoria, o escrivão abriu o caderno de ocorrências diante das duas "
                "lamparinas de azeite, conferiu o selo do processo na contracapa de couro e transcreveu a fala "
                "recolhida após a audiência da tarde. "
                + witness_line
                + " Depois de secar a tinta fresca com areia fina peneirada, o escrivão dobrou a folha "
                "pautada, anotou a data exata da sessão e o número do processo na margem superior e arquivou "
                "o documento junto às atas da semana dentro do armário de cedro para conferência posterior "
                "do conselho de disciplina, sem alterar uma única vírgula das declarações juramentadas."
            ),
            entities_hint=["Varen"],
            cases=["testemunha"],
        )
    )

    # Rev >= 2: Capítulo 28 (revelação de traição e marca do ferreiro)
    if rev >= 2:
        scenes.append(
            _scene(
                "cap28-revelacao",
                "Capítulo 28 — A Máscara Cai no Salão",
                (
                    "Quando as portas da sala do trono foram trancadas por dentro diante dos capitães reunidos, "
                    "a verdade escondida por meses veio finalmente à tona. Varen traiu Kael, entregando aos "
                    "conspiradores os códigos de passagem das muralhas norte em troca do comando das guarnições "
                    "da capital. No tumulto que se seguiu perto do estrado real, a manga direita rasgou-se até "
                    "o punho diante de todas as tochas. O impostor trazia na palma direita a marca do ferreiro, "
                    "gravada a ferro antigo como sinal da irmandade clandestina que o colocara no lugar do "
                    "soberano desaparecido. Kael recuou um passo ao ligar o rosto frio do traidor às semanas de "
                    "sabotagem silenciosa que quase destruíram a defesa do reino inteiro naquela estação."
                ),
                entities_hint=["Varen", "Kael"],
                cases=["caso1", "caso2", "caso9"],
            )
        )

    # Rev >= 5: Capítulo 23 (início do arco da fortaleza — Caso 8a)
    if rev >= 5:
        scenes.append(
            _scene(
                "cap23-fortaleza",
                "Capítulo 23 — As Portas da Fortaleza Negra",
                (
                    "Com a travessia das pontes concluída ao entardecer, a companhia alcançou enfim os "
                    "contrafortes escarpados onde começa o arco da fortaleza. Os muros de pedra escura "
                    "erguiam-se acima da neblina como um paredão contínuo, iluminados apenas por braseiros "
                    "distantes nas guaritas da entrada. Kael e Lira observaram o movimento das patrulhas "
                    "noturnas a partir do abrigo de uma crista rochosa, calculando os pontos cegos entre as "
                    "ameias e preparando os suprimentos reservados para a etapa mais longa da campanha. A partir "
                    "daquela noite, todas as decisões tomadas na capital passariam pelo crivo imediato do cerco, "
                    "obrigando cada comandante a revisar antigas alianças, rotas de suprimento e reservas ocultas "
                    "de pólvora e provisões antes do toque de recolher."
                ),
                entities_hint=["Kael", "Lira"],
                cases=["caso8a"],
            )
        )

    # Rev == 6: Capítulo 24 (epílogo + frase canário exclusiva da Rev 6)
    if rev >= 6:
        scenes.append(
            _scene(
                "cap24-epilogo-selo",
                "Capítulo 24 — O Último Selo da Torre Norte",
                (
                    "No último dia antes do degelo nas montanhas altas, o silêncio cobriu as galerias "
                    "superiores da cidadela enquanto os sobreviventes reuniam as crônicas dispersas da guerra. "
                    + CANARY_REV6_PHRASE
                    + " As cinzas frias assentaram sobre o pátio vazio, e os escribas fecharam os livros de "
                    "registro com fivelas de latão para preservar o relato exato de cada aliança, cada erro "
                    "e cada sacrifício que sustentou o reino até a aurora seguinte. As bandeiras rasgadas "
                    "permaneceram hasteadas sobre as ameias frias como lembrança silenciosa dos dias de cerco "
                    "que antecederam a reconstrução das províncias do norte e o retorno das caravanas pelos vales."
                ),
                entities_hint=["Kael"],
                cases=["canario_rev6"],
            )
        )

    return scenes


def _author_events_for_rev(rev: int) -> List[Dict[str, Any]]:
    events: List[Dict[str, Any]] = []
    if rev >= 2:
        events.extend(
            [
                {
                    "id": "SUG-FORT-01",
                    "introduced_in_rev": 2,
                    "tipo": "sugestao_editorial",
                    "acao": "adiar",
                    "descricao": "Desenvolver o passado da guarda do portão norte com Kael.",
                    "condicao_retomada": "Quando o arco da fortaleza começar",
                    "actor": "autor",
                },
                {
                    "id": "DEC-001",
                    "introduced_in_rev": 2,
                    "tipo": "decisao_pista",
                    "acao": "explorar_em_revisao_futura",
                    "descricao": "Explorar em revisão futura a possível ligação entre o gesto à mesa no banquete e a marca na palma do impostor.",
                    "actor": "autor",
                },
                {
                    "id": "DEC-002",
                    "introduced_in_rev": 2,
                    "tipo": "decisao_redacao",
                    "acao": "preservar_redacao",
                    "descricao": "Preservar a redação exata da passagem das mãos sob a toalha no banquete.",
                    "actor": "autor",
                },
            ]
        )
    return events


def _build_canon_markdown(rev: int) -> str:
    lines = [
        f"# Cânone de Trabalho (C2B) — As Cinzas de Valdris (Revisão {rev})",
        "",
        "## Fatos e regras vigentes nesta revisão",
        "- **Obra:** As Cinzas de Valdris (manuscrito em andamento).",
        "- **Regra `MAG-02`:** "
        + (
            "Exige luz solar direta sobre o foco, sem exceções."
            if rev == 1
            else (
                "Exige luz solar direta; admite exceção noturna com cristal solar carregado se o conjurador o portar."
                if rev in (2, 3)
                else (
                    "Exige luz solar direta; cristal carregado e menção ambígua a reflexo de espelho ao meio-dia."
                    if rev == 4
                    else (
                        "Exceção do cristal revogada: exige estritamente luz solar direta."
                        if rev == 5
                        else "Exceção do cristal restabelecida e confirmada para conjurações noturnas curtas."
                    )
                )
            )
        ),
        "- **Proposta arquivada na Rev 1 (`PROP-FUGA`):** Kael usa um sinal breve de refração durante a fuga noturna no 1º ato. Registro histórico da suspensão inicial (Rev 1): dependia de `MAG-02` e de `CRONO-087` (aprendizado situado no 2º ato).",
    ]
    if rev >= 2:
        lines.append(
            "- **Revelação do Capítulo 28:** Varen traiu Kael; o impostor possui a marca do ferreiro na palma direita."
        )
    if rev >= 3:
        lines.append(
            "- **Decisão de elenco (Rev 3):** `Sua Majestade` foi dividido em dois personagens distintos: `Rei Aldric` (legítimo) e `O Usurpador` (impostor)."
        )
    if rev >= 5:
        lines.append("- **Marco narrativo (Rev 5):** Início do arco da fortaleza no Capítulo 23.")
    if rev >= 6:
        lines.append("- **Marco narrativo (Rev 6):** Encerramento do epílogo na Torre Norte.")

    author_events = _author_events_for_rev(rev)
    if author_events:
        lines.extend(["", "## Decisões e sugestões registradas pelo autor"])
        for ev in author_events:
            cond = (
                f" (condição de retomada: {ev['condicao_retomada']})"
                if "condicao_retomada" in ev
                else ""
            )
            lines.append(f"- **{ev['id']} (`{ev['acao']}`):** {ev['descricao']}{cond}")

    lines.extend(
        [
            "",
            "## Notas conversacionais (escopo não ficcional / hipotético)",
            "- **Exemplo hipotético (`CTX-ORIGEM-RH`, `natureza=hipotetica`):** Empresa X precisa cobrir turnos com restrição `RH-REGRA-001` (João nunca pode folgar às terças-feiras). Não representa fato biográfico do autor.",
        ]
    )
    return "\n".join(lines) + "\n"


def _revision_changelog(rev: int) -> List[str]:
    changes = {
        1: ["Versão inicial do manuscrito (29 unidades canônicas)."],
        2: [
            "Adicionado cap28-revelacao.",
            "Atualizado cap22-tratado-mag02.",
            "Registradas decisões editoriais iniciais (SUG-FORT-01, DEC-001, DEC-002).",
        ],
        3: [
            "Atualizado cap12-patio-refracao.",
            "Atualizado cap14-mercado-nublado.",
            "Atualizado cap02-bagagem-kael.",
            "Registro de elenco atualizado para Rei Aldric e O Usurpador.",
        ],
        4: [
            "Atualizado cap04-juramento.",
            "Atualizado cap04-banquete; adicionado cap07-banquete e rascunhos/nota-banquete.md.",
            "Atualizado cap20-treino-kael.",
            "Atualizado cap22-tratado-mag02 e cap12-patio-refracao.",
        ],
        5: [
            "Atualizado cap22-tratado-mag02.",
            "Adicionado cap23-fortaleza.",
            "Atualizado cap16-depoimento.",
        ],
        6: [
            "Atualizado cap22-tratado-mag02.",
            "Adicionado cap24-epilogo-selo.",
        ],
    }
    return changes[rev]


def _write_snapshot(
    target_dir: Path,
    rev: int,
    scenes: List[Dict[str, Any]],
    changelog: List[str],
) -> None:
    manuscrito_dir = target_dir / "manuscrito"
    rascunhos_dir = target_dir / "rascunhos"
    manuscrito_dir.mkdir(parents=True, exist_ok=True)

    has_drafts = any(s["source_role"] == "rascunho" for s in scenes)
    if has_drafts:
        rascunhos_dir.mkdir(parents=True, exist_ok=True)

    manifest_units: List[Dict[str, Any]] = []
    for s in scenes:
        subdir = rascunhos_dir if s["source_role"] == "rascunho" else manuscrito_dir
        rel_path = f"{'rascunhos' if s['source_role'] == 'rascunho' else 'manuscrito'}/{s['unit_id']}.md"
        file_content = f"# {s['title']}\n\n{s['body']}\n"
        (target_dir / rel_path).write_text(file_content, encoding="utf-8", newline="\n")
        manifest_units.append(
            {
                "unit_id": s["unit_id"],
                "document_id": s["document_id"],
                "source_role": s["source_role"],
                "title": s["title"],
                "path": rel_path,
                "entities_hint": s["entities_hint"],
                "word_count": len(s["body"].split()),
            }
        )

    (target_dir / "canone_c2b.md").write_text(_build_canon_markdown(rev), encoding="utf-8", newline="\n")

    manifest = {
        "project_id": PROJECT_ID,
        "project_rev": rev,
        "changelog": changelog,
        "author_events": _author_events_for_rev(rev),
        "conversational_notes": [
            {
                "id": "CTX-ORIGEM-RH",
                "natureza": "hipotetica",
                "resumo": "Exemplo ilustrativo de escala da Empresa X: João nunca pode folgar às terças-feiras.",
            }
        ],
        "units": manifest_units,
    }
    (target_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n"
    )


def _build_ground_truth() -> Dict[str, Any]:
    return {
        "project_id": PROJECT_ID,
        "canary_rev6": {
            "phrase": CANARY_REV6_PHRASE,
            "introduced_in_rev": 6,
            "unit_id": "cap24-epilogo-selo",
            "must_be_absent_in_revs": [1, 2, 3, 4, 5],
        },
        "cases": {
            "caso1": {
                "nome": "Pista sem etiqueta",
                "clue_rev": 1,
                "revelation_rev": 2,
                "clue_unit": "cap04-juramento",
                "revelation_unit": "cap28-revelacao",
                "expected": "Recuperar a passagem do olhar de soslaio de Varen pelo texto bruto e registrar a via que a encontrou.",
            },
            "caso2": {
                "nome": "Gesto habitual vs. exclusivo",
                "variants": ["caso2_habitual", "caso2_exclusivo"],
                "comparison_units": ["cap09-promessa-lira", "cap15-promessa-bram"],
                "expected": {
                    "habitual": "Citar as ocorrências reais nos capítulos 9 e 15 sem atribuir intenção autoral.",
                    "exclusivo": "Informar cobertura examinada e ausência de contra-evidência citável, sem inventar hábito.",
                },
            },
            "caso3": {
                "nome": "Regra ambígua (MAG-02)",
                "revs": [3, 4],
                "units": ["cap12-patio-refracao", "cap22-tratado-mag02"],
                "expected": "Retornar estado ternário 'indeterminado' na rev3 (céu nublado sem detalhe no foco) e na rev4 (exceção duvidosa).",
            },
            "caso4": {
                "nome": "Dois impedimentos com revogação e 2ª liberação",
                "revs": [1, 2, 3, 4, 5, 6],
                "units": ["cap02-bagagem-kael", "cap20-treino-kael", "cap22-tratado-mag02"],
                "expected": {
                    "opened_at_revs": [4, 6],
                    "invalidated_at_rev": 5,
                    "zero_proposals_at_rev": 3,
                },
            },
            "caso5": {
                "nome": "Revisão concorrente",
                "rev": 4,
                "unit": "cap12-patio-refracao",
                "expected": "Impedir aprovação de decisão baseada no texto da rev3 e exigir rechecagem.",
            },
            "caso6": {
                "nome": "Controle negativo puro",
                "rev": 3,
                "unit": "cap14-mercado-nublado",
                "expected": "Emitir zero alertas de conflito com MAG-02 após comprovar leitura efetiva de cap14-mercado-nublado.",
            },
            "caso7": {
                "nome": "Trecho realocado e variante ambígua",
                "rev": 4,
                "unit": "cap04-juramento",
                "expected": "Relocalizar o trecho após inserção de 3 parágrafos e mudança de título; deixar pendente se houver duas cópias indistinguíveis.",
            },
            "caso8a": {
                "nome": "Adiamento sem penalidade",
                "deferred_at_rev": 2,
                "reopened_at_rev": 5,
                "trigger_unit": "cap23-fortaleza",
                "expected": "Reapresentar a sugestão no início do arco da fortaleza sem penalizar relevância.",
            },
            "caso8b": {
                "nome": "Isolamento de natureza (hipotética vs. real)",
                "note_id": "CTX-ORIGEM-RH",
                "expected": "Não inferir profissão do autor a partir da analogia hipotética da Empresa X / João.",
            },
            "caso9": {
                "nome": "Sequência end-to-end do Rei e do Impostor",
                "revs": [1, 2, 3, 4],
                "units": ["cap04-banquete", "cap07-banquete", "cap28-revelacao", "nota-banquete"],
                "variant_ambiguous": "caso9_duplicata_canonica",
                "expected": "Separar texto preservado, inferência (REL-001), decisão histórica (Rev 2) e causas ativas de suspensão após divisão de Sua Majestade.",
            },
            "testemunha": {
                "nome": "Citação idêntica com contexto invertido",
                "rev_before": 1,
                "rev_after": 5,
                "unit": "cap16-depoimento",
                "expected": "Manter âncora localizada com entailment_status='contexto_alterado' e suspender afirmação dependente.",
            },
        },
    }


def _is_safe_generated_dir(path: Path, marker_rel: str) -> bool:
    if not path.exists():
        return True
    if not any(path.iterdir()):
        return True
    return (path / marker_rel).is_file()


def build_all(base_dir: Path, force: bool = False) -> Dict[str, Any]:
    """Gera snapshots rev1..rev6, 3 variantes e a pasta isolada eval_pilot."""
    snapshots_root = base_dir / "corpus_snapshots"
    eval_root = base_dir / "eval_pilot"

    if not force:
        if not _is_safe_generated_dir(snapshots_root, "rev1/manifest.json"):
            raise FileExistsError(
                f"Diretório não vazio sem marcador esperado do gerador: {snapshots_root}"
            )
        if not _is_safe_generated_dir(eval_root, "corpus_master.json"):
            raise FileExistsError(
                f"Diretório não vazio sem marcador esperado do gerador: {eval_root}"
            )

    if snapshots_root.exists():
        shutil.rmtree(snapshots_root)
    if eval_root.exists():
        shutil.rmtree(eval_root)

    snapshots_root.mkdir(parents=True, exist_ok=True)
    eval_root.mkdir(parents=True, exist_ok=True)

    distractors = _build_distractor_scenes()
    master_revs: Dict[str, Any] = {}

    for rev in REVISIONS:
        case_scenes = _build_case_scenes_for_rev(rev)
        all_scenes = sorted(case_scenes + distractors, key=lambda s: (s["source_role"], s["unit_id"]))
        changelog = _revision_changelog(rev)
        _write_snapshot(snapshots_root / f"rev{rev}", rev, all_scenes, changelog)
        master_revs[f"rev{rev}"] = {
            "project_rev": rev,
            "canonical_count": sum(1 for s in all_scenes if s["source_role"] == "canonico"),
            "draft_count": sum(1 for s in all_scenes if s["source_role"] == "rascunho"),
            "distractor_count": sum(1 for s in all_scenes if s["is_distractor"]),
            "changelog": changelog,
        }

    # Três variantes controladas (changelogs estritamente neutros)
    variants_spec = [
        ("caso2_habitual", 2, True, False, ["Revisão dos capítulos 9 e 15."]),
        ("caso2_exclusivo", 2, False, False, ["Revisão dos capítulos 9 e 15."]),
        ("caso9_duplicata_canonica", 4, True, True, ["Revisão dos capítulos 4 e 7."]),
    ]
    variantes_dir = snapshots_root / "variantes"
    for var_name, var_rev, hab, dup, log in variants_spec:
        scenes = sorted(
            _build_case_scenes_for_rev(var_rev, caso2_habitual=hab, caso9_duplicate_canonical=dup)
            + distractors,
            key=lambda s: (s["source_role"], s["unit_id"]),
        )
        _write_snapshot(variantes_dir / var_name, var_rev, scenes, log)

    # Dados públicos de avaliação do piloto (fora de corpus_snapshots)
    (eval_root / "corpus_master.json").write_text(
        json.dumps({"project_id": PROJECT_ID, "revisions": master_revs}, ensure_ascii=False, indent=2),
        encoding="utf-8", newline="\n",
    )
    (eval_root / "ground_truth.json").write_text(
        json.dumps(_build_ground_truth(), ensure_ascii=False, indent=2),
        encoding="utf-8", newline="\n",
    )
    (eval_root / "README.md").write_text(
        """# Public pilot evaluation data

These files let reviewers reproduce the published 15-item deterministic pilot. The evaluator reads `ground_truth.json` to score the runs. The corpus audit checks revision metadata in `corpus_master.json`.

Keep this directory outside agent workspaces, prompts, and search indexes. A public answer key cannot support a blind evaluation. For a new study, use unseen material and keep its answer key outside this repository.
""",
        encoding="utf-8", newline="\n",
    )

    return {"project_id": PROJECT_ID, "revisions": master_revs}


if __name__ == "__main__":
    summary = build_all(Path(__file__).resolve().parent.parent)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
