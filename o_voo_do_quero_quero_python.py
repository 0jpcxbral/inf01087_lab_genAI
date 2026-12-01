# ==============================================================================
# O VOO DO QUERO-QUERO (VERSÃO PYTHON)
# Jogo arcade 2D com física baseada em delta-time, gráficos em Tkinter e
# suíte de testes automatizados com unittest (zero dependências externas).
#
# Como executar o jogo:
#   python voo_do_quero_quero.py
#
# Como executar os testes automatizados:
#   python voo_do_quero_quero.py --test
# ==============================================================================

import math  # Importa funções matemáticas (seno, cosseno) para animações suaves
import random  # Importa gerador pseudoaleatório para variar a altura dos vãos
import sys  # Importa acesso aos argumentos de linha de comando (sys.argv)
import time  # Importa relógio de alta precisão para cálculo de delta-time
import unittest  # Importa o framework padrão do Python para testes automatizados
from dataclasses import dataclass  # Facilita a criação de estruturas de dados limpas

# ==============================================================================
# 1. CONSTANTES DE CONFIGURAÇÃO DO JOGO
# ==============================================================================

LARGURA_TELA = 520  # Define a largura fixa da janela do jogo em pixels
ALTURA_TELA = 640  # Define a altura total da janela do jogo em pixels
ALTURA_CHAO = 96  # Define a altura reservada para a faixa de grama e terra
ALTURA_JOGAVEL = ALTURA_TELA - ALTURA_CHAO  # Calcula a área aérea onde o pássaro voa

GRAVIDADE = 1420.0  # Aceleração gravitacional aplicada ao pássaro (px/s²)
IMPULSO_ASA = -425.0  # Velocidade vertical negativa ao bater as asas (px/s)
VELOCIDADE_QUEDA_MAX = 600.0  # Limite máximo de velocidade de queda (px/s)

VELOCIDADE_BASE = 200.0  # Velocidade horizontal inicial dos muros (px/s)
VELOCIDADE_MAXIMA = 310.0  # Velocidade máxima atingida em pontuações altas
AUMENTO_VELOCIDADE_PONTO = 2.5  # Incremento de velocidade a cada muro vencido

LARGURA_MURO = 72.0  # Largura de cada obstáculo (muro) em pixels
VAO_INICIAL = 166.0  # Abertura vertical inicial do vão entre os muros
VAO_MINIMO = 132.0  # Abertura mínima permitida para manter o jogo justo
REDUCAO_VAO_PONTO = 0.65  # Redução sutil do vão conforme a pontuação sobe
DISTANCIA_ENTRE_MUROS = 270.0  # Espaçamento horizontal entre muros consecutivos

FPS_ALVO = 60  # Taxa de quadros por segundo desejada para a interface gráfica
INTERVALO_FRAME_MS = int(1000 / FPS_ALVO)  # Tempo aproximado entre quadros em ms


# ==============================================================================
# 2. FUNÇÃO AUXILIAR DE COLISÃO GEOMÉTRICA
# ==============================================================================

def colisao_circulo_retangulo(
    cx: float,  # Coordenada X do centro do círculo (pássaro)
    cy: float,  # Coordenada Y do centro do círculo (pássaro)
    raio: float,  # Raio da área de colisão (hitbox) do pássaro
    rx: float,  # Coordenada X do canto superior esquerdo do retângulo (muro)
    ry: float,  # Coordenada Y do canto superior esquerdo do retângulo (muro)
    rw: float,  # Largura do retângulo (muro)
    rh: float,  # Altura do retângulo (muro)
) -> bool:
    """Verifica matematicamente se um círculo colide com um retângulo."""
    if rw <= 0 or rh <= 0:  # Ignora retângulos sem área válida
        return False  # Sem área, não existe colisão possível
    ponto_x = max(rx, min(cx, rx + rw))  # Encontra o X do retângulo mais próximo do centro
    ponto_y = max(ry, min(cy, ry + rh))  # Encontra o Y do retângulo mais próximo do centro
    dx = cx - ponto_x  # Calcula a distância horizontal entre o centro e esse ponto
    dy = cy - ponto_y  # Calcula a distância vertical entre o centro e esse ponto
    return (dx * dx + dy * dy) < (raio * raio)  # Compara distâncias ao quadrado (evita raiz)


# ==============================================================================
# 3. ENTIDADES DO JOGO (DESACOPLADAS DA INTERFACE GRÁFICA)
# ==============================================================================

@dataclass
class QueroQuero:
    """Representa o estado físico e visual do pássaro quero-quero."""

    x: float = 135.0  # Posição horizontal fixa do pássaro na tela
    y: float = ALTURA_JOGAVEL * 0.45  # Posição vertical inicial próxima ao centro
    vy: float = 0.0  # Velocidade vertical atual em pixels por segundo
    raio: float = 15.0  # Raio da hitbox circular (levemente perdoadora)
    fase_asa: float = 0.0  # Fase senoidal usada para animar o bater das asas
    timer_batida: float = 0.0  # Temporizador para destacar a batida recém-executada

    def bater_asas(self) -> None:
        """Aplica o impulso vertical para cima e ativa a animação da asa."""
        self.vy = IMPULSO_ASA  # Define velocidade vertical negativa (sobe na tela)
        self.timer_batida = 1.0  # Reinicia a intensidade visual da batida de asa

    def resetar(self) -> None:
        """Restaura o quero-quero para a posição e estado inicial."""
        self.y = ALTURA_JOGAVEL * 0.45  # Reposiciona no meio da área jogável
        self.vy = 0.0  # Zera a velocidade vertical acumulada
        self.fase_asa = 0.0  # Reinicia o ciclo da animação de asa
        self.timer_batida = 0.0  # Zera o destaque de batida recente


@dataclass
class Muro:
    """Representa um obstáculo composto por muro superior, vão e muro inferior."""

    x: float  # Posição horizontal esquerda do muro
    largura: float  # Largura do muro em pixels
    centro_vao_y: float  # Coordenada Y do centro da passagem (vão)
    altura_vao: float  # Altura total da passagem livre entre os muros
    ultrapassado: bool = False  # Marca se o pássaro já pontuou neste muro

    @property
    def altura_superior(self) -> float:
        """Retorna a altura do segmento superior do muro (do topo até o vão)."""
        return max(0.0, self.centro_vao_y - self.altura_vao / 2.0)  # Garante valor não negativo

    @property
    def inicio_inferior_y(self) -> float:
        """Retorna a coordenada Y onde começa o segmento inferior do muro."""
        return self.centro_vao_y + self.altura_vao / 2.0  # Base inferior do vão

    @property
    def altura_inferior(self) -> float:
        """Retorna a altura do segmento inferior do muro (do vão até o chão)."""
        return max(0.0, ALTURA_JOGAVEL - self.inicio_inferior_y)  # Garante valor não negativo


# ==============================================================================
# 4. MOTOR DO JOGO (REGRAS, FÍSICA, PONTUAÇÃO E DIFICULDADE)
# ==============================================================================

class MotorJogo:
    """Gerencia toda a lógica do Voo do Quero-Quero sem depender de janelas."""

    def __init__(self, gerador_aleatorio: random.Random | None = None) -> None:
        """Inicializa o estado interno do motor com gerador opcional para testes."""
        self.rng = gerador_aleatorio or random.Random()  # Permite semente fixa em testes
        self.modo = "MENU"  # Estados possíveis: 'MENU', 'JOGANDO', 'PAUSADO', 'FIM'
        self.passaro = QueroQuero()  # Instancia o pássaro principal do jogo
        self.muros: list[Muro] = []  # Lista dinâmica de muros ativos no cenário
        self.pontuacao = 0  # Contador de muros ultrapassados na partida atual
        self.recorde = 0  # Maior pontuação alcançada na sessão atual
        self.tempo_total = 0.0  # Relógio interno usado para oscilações e paralaxe
        self.deslocamento_chao = 0.0  # Deslocamento horizontal da textura do chão
        self.deslocamento_colina = 0.0  # Deslocamento lento das coxilhas de fundo

    def velocidade_atual(self) -> float:
        """Calcula a velocidade dos muros conforme a progressão da pontuação."""
        calculada = VELOCIDADE_BASE + self.pontuacao * AUMENTO_VELOCIDADE_PONTO  # Fórmula linear
        return min(VELOCIDADE_MAXIMA, calculada)  # Aplica teto máximo de velocidade

    def vao_atual(self) -> float:
        """Calcula a altura do vão dos novos muros conforme a pontuação."""
        calculado = VAO_INICIAL - self.pontuacao * REDUCAO_VAO_PONTO  # Redução gradual
        return max(VAO_MINIMO, calculado)  # Mantém abertura mínima jogável

    def iniciar(self) -> None:
        """Inicia uma nova partida limpando obstáculos e aplicando o primeiro voo."""
        self.modo = "JOGANDO"  # Alterna o estado do motor para partida ativa
        self.pontuacao = 0  # Zera a pontuação da nova rodada
        self.muros.clear()  # Remove muros remanescentes da partida anterior
        self.passaro.resetar()  # Restaura posição e velocidade do quero-quero
        self.passaro.bater_asas()  # Dá o primeiro impulso para resposta imediata

    def alternar_pausa(self) -> None:
        """Pausa a partida se estiver jogando, ou retoma se estiver pausada."""
        if self.modo == "JOGANDO":  # Só pausa se houver partida em andamento
            self.modo = "PAUSADO"  # Congela atualizações de física e obstáculos
        elif self.modo == "PAUSADO":  # Se já estiver pausado, retoma o jogo
            self.modo = "JOGANDO"  # Reativa o fluxo normal da partida

    def acao_bater_asas(self) -> None:
        """Trata o comando do jogador (Espaço, Seta Cima ou Clique)."""
        if self.modo == "MENU":  # No menu inicial, o primeiro toque inicia o jogo
            self.iniciar()  # Começa a partida imediatamente
        elif self.modo == "JOGANDO":  # Durante o voo, impulsiona o pássaro
            self.passaro.bater_asas()  # Aplica velocidade vertical para cima
        elif self.modo == "FIM":  # Na tela de fim de jogo, reinicia a partida
            self.iniciar()  # Prepara nova tentativa instantaneamente

    def gerar_muro(self, pos_x: float) -> Muro:
        """Cria um novo muro à direita com vão em altura aleatória e alcançável."""
        vao = self.vao_atual()  # Obtém a abertura adequada para a pontuação atual
        margem_topo = 62.0  # Espaço mínimo entre o topo da tela e o início do vão
        margem_base = 68.0  # Espaço mínimo entre o fim do vão e o chão
        centro_min = margem_topo + vao / 2.0  # Limite superior para o centro do vão
        centro_max = ALTURA_JOGAVEL - margem_base - vao / 2.0  # Limite inferior

        if self.muros:  # Se já existir muro anterior, evita saltos bruscos demais
            anterior_y = self.muros[-1].centro_vao_y  # Consulta altura do último vão
            delta_max = 165.0  # Variação vertical máxima entre muros vizinhos
            limite_sup = max(centro_min, anterior_y - delta_max)  # Restringe subida
            limite_inf = min(centro_max, anterior_y + delta_max)  # Restringe descida
            centro_y = self.rng.uniform(limite_sup, limite_inf)  # Sorteia na faixa justa
        else:  # Para o primeiro muro da partida, sorteia em toda a faixa válida
            centro_y = self.rng.uniform(centro_min, centro_max)  # Altura inicial

        novo_muro = Muro(  # Instancia o muro com as dimensões calculadas
            x=pos_x,  # Posição inicial fora da borda direita
            largura=LARGURA_MURO,  # Largura padrão configurada
            centro_vao_y=centro_y,  # Centro vertical da passagem
            altura_vao=vao,  # Abertura total do vão
        )
        self.muros.append(novo_muro)  # Adiciona o muro à lista de obstáculos ativos
        return novo_muro  # Retorna referência útil para inspeção e testes

    def _encerrar_partida(self) -> None:
        """Muda o estado para FIM e atualiza o recorde caso tenha sido superado."""
        self.modo = "FIM"  # Trava a física e sinaliza Game Over para a interface
        if self.pontuacao > self.recorde:  # Compara pontuação atual com o recorde
            self.recorde = self.pontuacao  # Salva o novo melhor resultado

    def atualizar(self, dt: float) -> None:
        """Avança a simulação do jogo em `dt` segundos (independente do FPS)."""
        if dt <= 0:  # Protege contra intervalos nulos ou negativos
            return  # Ignora atualizações sem tempo decorrido

        dt = min(dt, 0.05)  # Limita dt máximo para evitar saltos ao travar a janela
        if self.modo == "PAUSADO":  # Em pausa, nada se move no mundo do jogo
            return  # Encerra a atualização imediatamente

        self.tempo_total += dt  # Acumula o tempo total para animações senoidais

        if self.modo == "MENU":  # No menu, o quero-quero plana suavemente no ar
            self.deslocamento_chao = (self.deslocamento_chao + 80.0 * dt) % 48.0  # Move chão
            self.deslocamento_colina = (self.deslocamento_colina + 14.0 * dt) % 360.0  # Fundo
            self.passaro.y = ALTURA_JOGAVEL * 0.45 + math.sin(self.tempo_total * 3.5) * 10.0  # Flutua
            self.passaro.fase_asa += dt * 8.0  # Mantém batida calma das asas
            return  # Não executa gravidade nem obstáculos no menu

        if self.modo != "JOGANDO":  # No modo FIM, mantém a cena congelada no impacto
            return  # Sai da atualização até o jogador reiniciar

        velocidade = self.velocidade_atual()  # Obtém velocidade horizontal atual
        self.deslocamento_chao = (self.deslocamento_chao + velocidade * dt) % 48.0  # Paralaxe chão
        self.deslocamento_colina = (self.deslocamento_colina + velocidade * 0.18 * dt) % 360.0  # Fundo

        # Atualiza física vertical do quero-quero
        self.passaro.vy = min(VELOCIDADE_QUEDA_MAX, self.passaro.vy + GRAVIDADE * dt)  # Gravidade
        self.passaro.y += self.passaro.vy * dt  # Integra posição vertical pela velocidade

        # Aplica teto suave para impedir o pássaro de sumir acima da janela
        limite_teto = self.passaro.raio + 4.0  # Margem superior segura
        if self.passaro.y < limite_teto:  # Detecta contato com o topo da tela
            self.passaro.y = limite_teto  # Mantém o pássaro dentro do quadro
            if self.passaro.vy < 0:  # Se ainda estiver subindo
                self.passaro.vy = 0.0  # Zera o impulso ascendente sem matar

        # Atualiza animação das asas
        if self.passaro.timer_batida > 0.0:  # Durante batida recente, acelera asa
            self.passaro.timer_batida = max(0.0, self.passaro.timer_batida - dt * 4.5)  # Decai timer
            self.passaro.fase_asa += dt * 22.0  # Movimento rápido da asa
        else:  # Em planeio/queda, movimento mais suave
            self.passaro.fase_asa += dt * 7.5  # Movimento contínuo suave

        # Controla geração contínua de novos muros vindos da direita
        ponto_spawn = LARGURA_TELA + 30.0  # Nasce logo após a borda direita
        if not self.muros:  # Se não houver nenhum muro na tela
            self.gerar_muro(ponto_spawn)  # Cria o primeiro muro da partida
        elif self.muros[-1].x <= ponto_spawn - DISTANCIA_ENTRE_MUROS:  # Espaço suficiente
            self.gerar_muro(ponto_spawn)  # Gera o próximo muro mantendo ritmo constante

        # Move muros, contabiliza pontuação e testa colisões
        for muro in self.muros:  # Percorre cada obstáculo ativo
            muro.x -= velocidade * dt  # Desloca o muro da direita para a esquerda

            # Pontua assim que o centro do muro passa pela posição X do pássaro
            if not muro.ultrapassado and (muro.x + muro.largura * 0.5) < self.passaro.x:
                muro.ultrapassado = True  # Evita pontuar mais de uma vez no mesmo muro
                self.pontuacao += 1  # Incrementa a pontuação do jogador

            # Testa colisão contra a parte superior do muro
            colidiu_topo = colisao_circulo_retangulo(
                self.passaro.x,  # Centro X do pássaro
                self.passaro.y,  # Centro Y do pássaro
                self.passaro.raio,  # Raio da hitbox do pássaro
                muro.x,  # Início X do muro
                0.0,  # Topo do muro começa no topo da tela
                muro.largura,  # Largura do muro
                muro.altura_superior,  # Altura até o início do vão
            )

            # Testa colisão contra a parte inferior do muro
            colidiu_base = colisao_circulo_retangulo(
                self.passaro.x,  # Centro X do pássaro
                self.passaro.y,  # Centro Y do pássaro
                self.passaro.raio,  # Raio da hitbox do pássaro
                muro.x,  # Início X do muro
                muro.inicio_inferior_y,  # Começa logo abaixo do vão
                muro.largura,  # Largura do muro
                muro.altura_inferior,  # Altura até o nível do chão
            )

            if colidiu_topo or colidiu_base:  # Se encostou em qualquer parte do muro
                self._encerrar_partida()  # Encerra a partida imediatamente
                return  # Interrompe o loop de verificação

        # Remove muros que já saíram completamente pela borda esquerda
        self.muros = [m for m in self.muros if (m.x + m.largura) > -20.0]  # Limpa memória

        # Verifica colisão com o chão
        if self.passaro.y + self.passaro.raio >= ALTURA_JOGAVEL:  # Tocou a grama
            self.passaro.y = ALTURA_JOGAVEL - self.passaro.raio  # Apoia no solo
            self._encerrar_partida()  # Encerra a partida


# ==============================================================================
# 5. INTERFACE GRÁFICA EM TKINTER (CENÁRIO DOS PAMPAS E QUERO-QUERO)
# ==============================================================================

class InterfaceGrafica:
    """Renderiza o jogo usando Tkinter Canvas e captura teclado e mouse."""

    def __init__(self, motor: MotorJogo) -> None:
        """Cria a janela principal, o canvas e vincula os controles."""
        import tkinter as tk  # Importa Tkinter sob demanda (permite testes sem display)

        self.tk = tk  # Guarda referência ao módulo tkinter
        self.motor = motor  # Conecta a interface ao motor lógico do jogo
        self.raiz = tk.Tk()  # Cria a janela raiz do sistema operacional
        self.raiz.title("O Voo do Quero-Quero")  # Define o título da janela
        self.raiz.resizable(False, False)  # Mantém proporção exata do cenário
        self.raiz.configure(bg="#1b1320")  # Cor de fundo escura para a moldura

        # Cria a área de desenho (Canvas) com as dimensões lógicas do jogo
        self.canvas = tk.Canvas(
            self.raiz,  # Janela pai do canvas
            width=LARGURA_TELA,  # Largura do canvas em pixels
            height=ALTURA_TELA,  # Altura do canvas em pixels
            highlightthickness=0,  # Remove borda padrão de foco do Tkinter
            bg="#3b2d5e",  # Cor de fundo inicial antes do primeiro desenho
        )
        self.canvas.pack()  # Posiciona o canvas preenchendo a janela

        # Vincula eventos de teclado e mouse aos comandos do jogo
        self.raiz.bind("<space>", self._on_voar)  # Barra de espaço bate as asas
        self.raiz.bind("<Up>", self._on_voar)  # Seta para cima bate as asas
        self.raiz.bind("w", self._on_voar)  # Tecla W minúscula bate as asas
        self.raiz.bind("W", self._on_voar)  # Tecla W maiúscula bate as asas
        self.raiz.bind("p", self._on_pausa)  # Tecla P pausa/retoma o jogo
        self.raiz.bind("P", self._on_pausa)  # Tecla P maiúscula pausa/retoma
        self.raiz.bind("<Escape>", self._on_pausa)  # Tecla ESC pausa/retoma
        self.canvas.bind("<Button-1>", self._on_voar)  # Clique esquerdo também voa

        self.ultimo_tempo = time.perf_counter()  # Marca instante inicial do loop
        self.ativo = True  # Flag para encerrar o loop limpo ao fechar a janela
        self.raiz.protocol("WM_DELETE_WINDOW", self._on_fechar)  # Intercepta fechamento

    def _on_voar(self, _evento: object) -> None:
        """Callback acionado ao pressionar Espaço, Seta Cima, W ou clicar."""
        self.motor.acao_bater_asas()  # Delega a ação diretamente ao motor lógico

    def _on_pausa(self, _evento: object) -> None:
        """Callback acionado ao pressionar P ou ESC."""
        self.motor.alternar_pausa()  # Alterna entre JOGANDO e PAUSADO

    def _on_fechar(self) -> None:
        """Encerra o loop de renderização e fecha a janela com segurança."""
        self.ativo = False  # Sinaliza parada do loop de animação
        self.raiz.destroy()  # Destrói a janela Tkinter

    def _desenhar_ceu(self) -> None:
        """Desenha um pôr do sol em faixas de cor e o sol poente dos pampas."""
        faixas = [  # Lista de cores representando o gradiente do entardecer
            "#3b2d5e",  # Roxo profundo no alto do céu
            "#673c66",  # Lilás entardecer
            "#9e4e6a",  # Rosa queimado
            "#d96e55",  # Laranja avermelhado
            "#f29e52",  # Dourado quente
            "#fcd47c",  # Amarelo suave próximo ao horizonte
        ]
        altura_faixa = ALTURA_JOGAVEL / len(faixas)  # Divide o céu em faixas iguais
        for indice, cor in enumerate(faixas):  # Percorre cada faixa do topo à base
            y1 = indice * altura_faixa  # Topo da faixa atual
            y2 = y1 + altura_faixa + 1  # Base da faixa (+1 evita frestas)
            self.canvas.create_rectangle(0, y1, LARGURA_TELA, y2, fill=cor, outline="")  # Pinta

        # Desenha o sol poente com halo translúcido simulado por círculos concêntricos
        sol_x = LARGURA_TELA * 0.74  # Posição horizontal do sol à direita
        sol_y = ALTURA_JOGAVEL * 0.56  # Posição vertical próxima às coxilhas
        self.canvas.create_oval(sol_x - 62, sol_y - 62, sol_x + 62, sol_y + 62, fill="#f7b768", outline="")  # Halo
        self.canvas.create_oval(sol_x - 38, sol_y - 38, sol_x + 38, sol_y + 38, fill="#fff6cc", outline="")  # Sol

    def _desenhar_coxilhas(self) -> None:
        """Desenha silhuetas suaves de colinas (coxilhas) em paralaxe."""
        pontos: list[float] = [0.0, ALTURA_JOGAVEL]  # Inicia polígono no canto inferior esquerdo
        for x in range(0, LARGURA_TELA + 24, 24):  # Amostra pontos ao longo da largura
            onda = math.sin((x + self.motor.deslocamento_colina) * 0.015) * 24.0  # Curva suave
            pontos.extend([float(x), ALTURA_JOGAVEL - 68.0 + onda])  # Adiciona vértice da colina
        pontos.extend([float(LARGURA_TELA), ALTURA_JOGAVEL])  # Fecha no canto inferior direito
        self.canvas.create_polygon(pontos, fill="#5c334a", outline="")  # Preenche a silhueta

    def _desenhar_muros(self) -> None:
        """Desenha cada muro com corpo de tijolos e capitel de pedra na borda do vão."""
        for muro in self.motor.muros:  # Itera sobre todos os muros visíveis
            x1 = muro.x  # Borda esquerda do muro
            x2 = muro.x + muro.largura  # Borda direita do muro

            # Desenha o segmento superior se tiver altura positiva
            if muro.altura_superior > 0:  # Evita desenhar retângulo vazio
                y_fim = muro.altura_superior  # Onde termina o muro superior
                self.canvas.create_rectangle(x1, 0, x2, y_fim, fill="#b85a38", outline="#4a1f12", width=2)  # Tijolo
                self.canvas.create_rectangle(x1 - 4, y_fim - 18, x2 + 4, y_fim, fill="#d6c7b8", outline="#4a1f12", width=2)  # Pedra

            # Desenha o segmento inferior se tiver altura positiva
            if muro.altura_inferior > 0:  # Evita desenhar retângulo vazio
                y_ini = muro.inicio_inferior_y  # Onde começa o muro inferior
                self.canvas.create_rectangle(x1, y_ini, x2, ALTURA_JOGAVEL, fill="#b85a38", outline="#4a1f12", width=2)  # Tijolo
                self.canvas.create_rectangle(x1 - 4, y_ini, x2 + 4, y_ini + 18, fill="#d6c7b8", outline="#4a1f12", width=2)  # Pedra

    def _desenhar_chao(self) -> None:
        """Desenha a terra, a faixa de grama e os tufos em movimento contínuo."""
        y = ALTURA_JOGAVEL  # Linha exata onde o chão começa
        self.canvas.create_rectangle(0, y, LARGURA_TELA, ALTURA_TELA, fill="#523322", outline="")  # Terra
        self.canvas.create_rectangle(0, y, LARGURA_TELA, y + 18, fill="#558b2f", outline="")  # Grama
        self.canvas.create_line(0, y, LARGURA_TELA, y, fill="#2d1b10", width=3)  # Contorno nítido

        # Desenha tufos de capim repetidos para reforçar a sensação de velocidade
        inicio = -int(self.motor.deslocamento_chao)  # Desloca conforme o movimento
        for gx in range(inicio, LARGURA_TELA + 48, 48):  # Espaça tufos a cada 48px
            self.canvas.create_polygon(gx, y + 18, gx + 10, y + 6, gx + 20, y + 18, fill="#33691e", outline="")  # Tufo

    def _desenhar_quero_quero(self) -> None:
        """Desenha o pássaro quero-quero com penacho, faixa preta no peito e bico rosado."""
        p = self.motor.passaro  # Atalho para os dados do pássaro
        x, y = p.x, p.y  # Coordenadas centrais atuais
        desloc_asa = math.sin(p.fase_asa) * (10.0 + p.timer_batida * 6.0)  # Movimento vertical da asa

        # Cauda branca com ponta preta
        self.canvas.create_polygon(x - 14, y + 2, x - 30, y - 4, x - 28, y + 8, fill="#1e293b", outline="")  # Cauda

        # Corpo principal (barriga branca e dorso cinza-acastanhado)
        self.canvas.create_oval(x - 19, y - 12, x + 19, y + 14, fill="#f8fafc", outline="#334155", width=1.5)  # Corpo
        self.canvas.create_arc(x - 19, y - 12, x + 19, y + 10, start=0, extent=180, fill="#8b8178", outline="")  # Dorso

        # Faixa preta característica no peito do quero-quero
        self.canvas.create_oval(x + 2, y - 2, x + 16, y + 13, fill="#18181b", outline="")  # Peito preto

        # Cabeça cinza-claro, testa preta e penacho fino atrás da cabeça
        self.canvas.create_oval(x + 5, y - 17, x + 23, y + 1, fill="#e2e8f0", outline="#334155", width=1.2)  # Cabeça
        self.canvas.create_line(x + 8, y - 15, x - 6, y - 22 - p.timer_batida * 3, fill="#18181b", width=2.5)  # Penacho
        self.canvas.create_oval(x + 15, y - 12, x + 21, y - 6, fill="#dc2626", outline="")  # Anel ocular vermelho
        self.canvas.create_oval(x + 17, y - 10, x + 20, y - 7, fill="#0f172a", outline="")  # Pupila

        # Bico rosado com ponta preta
        self.canvas.create_polygon(x + 21, y - 10, x + 33, y - 7, x + 21, y - 4, fill="#f47286", outline="")  # Base bico
        self.canvas.create_polygon(x + 28, y - 8.5, x + 33, y - 7, x + 28, y - 5.5, fill="#18181b", outline="")  # Ponta

        # Asa frontal animada subindo e descendo conforme a batida
        self.canvas.create_polygon(
            x - 8, y,  # Raiz da asa no corpo
            x + 6, y - 3,  # Borda dianteira da asa
            x - 16, y - 4 + desloc_asa,  # Ponta da asa que oscila com a batida
            fill="#6b625a",  # Cor cinza-acastanhada da pena
            outline="#18181b",  # Contorno escuro para destaque
            width=1.5,  # Espessura do traço
        )

    def _desenhar_hud_e_telas(self) -> None:
        """Desenha o placar no topo e os painéis de Menu, Pausa e Fim de Jogo."""
        cx = LARGURA_TELA / 2.0  # Centro horizontal da tela para alinhar textos

        if self.motor.modo in ("JOGANDO", "PAUSADO"):  # Exibe placar grande durante o voo
            self.canvas.create_text(cx + 2, 54, text=str(self.motor.pontuacao), font=("Helvetica", 40, "bold"), fill="#451a03")  # Sombra
            self.canvas.create_text(cx, 52, text=str(self.motor.pontuacao), font=("Helvetica", 40, "bold"), fill="#ffffff")  # Placar

        if self.motor.modo == "MENU":  # Tela de boas-vindas
            self.canvas.create_text(cx + 2, 132, text="O Voo do Quero-Quero", font=("Helvetica", 30, "bold"), fill="#451a03")  # Sombra
            self.canvas.create_text(cx, 130, text="O Voo do Quero-Quero", font=("Helvetica", 30, "bold"), fill="#fff7ed")  # Título
            self.canvas.create_rectangle(cx - 175, 405, cx + 175, 455, fill="#2d1b10", outline="#fde68a", width=2)  # Caixa instrução
            self.canvas.create_text(cx, 430, text="ESPAÇO, ↑ ou CLIQUE para voar", font=("Helvetica", 13, "bold"), fill="#fff7ed")  # Texto

        elif self.motor.modo == "PAUSADO":  # Painel central de pausa
            self.canvas.create_rectangle(cx - 140, 230, cx + 140, 345, fill="#fffbeb", outline="#78350f", width=3)  # Cartão
            self.canvas.create_text(cx, 270, text="JOGO PAUSADO", font=("Helvetica", 20, "bold"), fill="#7c2d12")  # Título
            self.canvas.create_text(cx, 310, text="Pressione P ou ESC para continuar", font=("Helvetica", 11, "bold"), fill="#78350f")  # Dica

        elif self.motor.modo == "FIM":  # Painel de Fim de Jogo com pontuação e recorde
            self.canvas.create_rectangle(cx - 160, 190, cx + 160, 390, fill="#fffbeb", outline="#78350f", width=4)  # Cartão
            self.canvas.create_text(cx, 228, text="FIM DE JOGO!", font=("Helvetica", 24, "bold"), fill="#9a3412")  # Título
            self.canvas.create_text(cx, 275, text=f"Pontuação: {self.motor.pontuacao}", font=("Helvetica", 18, "bold"), fill="#451a03")  # Pontos
            self.canvas.create_text(cx, 310, text=f"Recorde: {self.motor.recorde}", font=("Helvetica", 15, "bold"), fill="#92400e")  # Recorde
            self.canvas.create_text(cx, 358, text="ESPAÇO ou CLIQUE para jogar de novo", font=("Helvetica", 11, "bold"), fill="#78350f")  # Ação

    def _ciclo_frame(self) -> None:
        """Executa um passo do loop principal: mede dt, atualiza e redesenha."""
        if not self.ativo:  # Aborta caso a janela já tenha sido fechada
            return  # Impede chamadas agendadas após destruição da janela

        agora = time.perf_counter()  # Lê o relógio atual em segundos
        dt = agora - self.ultimo_tempo  # Calcula o tempo real desde o último quadro
        self.ultimo_tempo = agora  # Atualiza referência para o próximo quadro

        self.motor.atualizar(dt)  # Avança toda a lógica e física do jogo

        self.canvas.delete("all")  # Limpa o quadro anterior antes de redesenhar
        self._desenhar_ceu()  # Camada 1: céu e sol
        self._desenhar_coxilhas()  # Camada 2: colinas de fundo
        self._desenhar_muros()  # Camada 3: obstáculos com vãos
        self._desenhar_chao()  # Camada 4: solo e grama
        self._desenhar_quero_quero()  # Camada 5: personagem principal
        self._desenhar_hud_e_telas()  # Camada 6: placar e overlays

        self.raiz.after(INTERVALO_FRAME_MS, self._ciclo_frame)  # Agenda próximo quadro

    def executar(self) -> None:
        """Inicia o loop de quadros e abre a janela interativa do Tkinter."""
        self.ultimo_tempo = time.perf_counter()  # Sincroniza relógio inicial
        self._ciclo_frame()  # Dispara o primeiro quadro da animação
        self.raiz.mainloop()  # Mantém a janela aberta processando eventos


# ==============================================================================
# 6. SUÍTE DE TESTES AUTOMATIZADOS (UNITTEST)
# ==============================================================================

class TestesVooDoQueroQuero(unittest.TestCase):
    """Valida física, colisões, pontuação, dificuldade progressiva e estados."""

    def setUp(self) -> None:
        """Prepara um motor limpo e determinístico antes de cada teste."""
        self.motor = MotorJogo(gerador_aleatorio=random.Random(42))  # Semente fixa

    def test_estado_inicial_do_motor(self) -> None:
        """Verifica se o jogo inicia no MENU com pontuação zero e sem muros."""
        self.assertEqual(self.motor.modo, "MENU")  # Deve começar na tela inicial
        self.assertEqual(self.motor.pontuacao, 0)  # Pontuação inicial deve ser zero
        self.assertEqual(len(self.motor.muros), 0)  # Nenhum muro gerado ainda

    def test_bater_asas_aplica_impulso_vertical(self) -> None:
        """Verifica se bater as asas aplica impulso negativo (para cima)."""
        self.motor.iniciar()  # Inicia a partida no modo JOGANDO
        self.assertEqual(self.motor.passaro.vy, IMPULSO_ASA)  # Impulso inicial aplicado
        self.motor.passaro.vy = 200.0  # Simula o pássaro caindo
        self.motor.acao_bater_asas()  # Jogador aperta Espaço/Clique
        self.assertEqual(self.motor.passaro.vy, IMPULSO_ASA)  # Velocidade volta a subir

    def test_gravidade_faz_passaro_cair(self) -> None:
        """Verifica se a gravidade aumenta a velocidade de queda e o Y."""
        self.motor.iniciar()  # Entra no modo JOGANDO
        self.motor.passaro.vy = 0.0  # Parte do repouso vertical
        y_inicial = self.motor.passaro.y  # Guarda altura inicial
        self.motor.atualizar(0.04)  # Avança 40ms de simulação
        self.assertGreater(self.motor.passaro.vy, 0.0)  # Velocidade ficou positiva (caindo)
        self.assertGreater(self.motor.passaro.y, y_inicial)  # Y aumentou (desceu na tela)

    def test_teto_suave_impede_passaro_sair_por_cima(self) -> None:
        """Verifica se o teto segura o pássaro sem encerrar a partida."""
        self.motor.iniciar()  # Entra no modo JOGANDO
        self.motor.passaro.y = 5.0  # Posiciona muito perto da borda superior
        self.motor.passaro.vy = -400.0  # Simula subida forte em direção ao topo
        self.motor.atualizar(0.02)  # Executa um passo da física
        self.assertEqual(self.motor.modo, "JOGANDO")  # Não deve causar Game Over
        self.assertGreaterEqual(self.motor.passaro.y, self.motor.passaro.raio + 4.0)  # Respeita teto
        self.assertEqual(self.motor.passaro.vy, 0.0)  # Velocidade ascendente zerada

    def test_passagem_pelo_vao_pontua_apenas_uma_vez(self) -> None:
        """Verifica se passar limpo pelo vão soma 1 ponto sem duplicar."""
        self.motor.iniciar()  # Entra no modo JOGANDO
        self.motor.passaro.y = 260.0  # Posiciona o pássaro na altura do vão
        self.motor.passaro.vy = 0.0  # Mantém voo nivelado no instante do teste
        muro = Muro(  # Cria muro alinhado exatamente com a altura do pássaro
            x=self.motor.passaro.x - (LARGURA_MURO / 2.0) + 2.0,  # Prestes a cruzar centro
            largura=LARGURA_MURO,  # Largura padrão
            centro_vao_y=260.0,  # Vão exatamente onde o pássaro está
            altura_vao=160.0,  # Abertura confortável
        )
        self.motor.muros = [muro]  # Injeta o muro controlado no motor
        self.motor.atualizar(0.03)  # Move o muro para a esquerda cruzando o pássaro
        self.assertEqual(self.motor.modo, "JOGANDO")  # Não houve colisão
        self.assertEqual(self.motor.pontuacao, 1)  # Somou exatamente 1 ponto
        self.motor.atualizar(0.03)  # Avança mais um quadro após ultrapassar
        self.assertEqual(self.motor.pontuacao, 1)  # Não deve pontuar novamente

    def test_colisao_com_muro_superior_encerra_partida(self) -> None:
        """Verifica se encostar no muro superior aciona o modo FIM."""
        self.motor.iniciar()  # Entra no modo JOGANDO
        self.motor.passaro.y = 40.0  # Posiciona o pássaro alto, fora do vão
        self.motor.passaro.vy = 0.0  # Sem deslocamento brusco
        muro = Muro(  # Muro com vão lá embaixo (centro em 350)
            x=self.motor.passaro.x - 10.0,  # Sobrepõe horizontalmente o pássaro
            largura=LARGURA_MURO,  # Largura padrão
            centro_vao_y=350.0,  # Vão distante da posição do pássaro
            altura_vao=140.0,  # Altura do vão
        )
        self.motor.muros = [muro]  # Injeta o obstáculo no motor
        self.motor.atualizar(0.01)  # Executa detecção de colisão
        self.assertEqual(self.motor.modo, "FIM")  # Partida deve encerrar

    def test_colisao_com_chao_encerra_partida(self) -> None:
        """Verifica se atingir o nível do chão encerra a partida."""
        self.motor.iniciar()  # Entra no modo JOGANDO
        self.motor.passaro.y = ALTURA_JOGAVEL - 2.0  # Coloca o pássaro tocando o solo
        self.motor.passaro.vy = 100.0  # Em direção ao chão
        self.motor.atualizar(0.02)  # Processa a colisão com o solo
        self.assertEqual(self.motor.modo, "FIM")  # Deve ir para Game Over

    def test_dificuldade_progressiva_respeita_limites(self) -> None:
        """Verifica se velocidade cresce até o teto e vão encolhe até o mínimo."""
        self.motor.pontuacao = 0  # Pontuação inicial
        self.assertEqual(self.motor.velocidade_atual(), VELOCIDADE_BASE)  # Velocidade base
        self.assertEqual(self.motor.vao_atual(), VAO_INICIAL)  # Vão inicial

        self.motor.pontuacao = 1000  # Pontuação extrema para testar limites
        self.assertEqual(self.motor.velocidade_atual(), VELOCIDADE_MAXIMA)  # Não passa do máximo
        self.assertEqual(self.motor.vao_atual(), VAO_MINIMO)  # Não fica menor que o mínimo

    def test_pausa_congela_fisica_e_retoma(self) -> None:
        """Verifica se pausar impede o pássaro de cair e retomar devolve o fluxo."""
        self.motor.iniciar()  # Inicia partida
        y_antes = self.motor.passaro.y  # Registra posição antes de pausar
        self.motor.alternar_pausa()  # Entra em PAUSADO
        self.assertEqual(self.motor.modo, "PAUSADO")  # Confirma estado pausado
        self.motor.atualizar(0.05)  # Tenta avançar o tempo enquanto pausado
        self.assertEqual(self.motor.passaro.y, y_antes)  # Posição não pode mudar
        self.motor.alternar_pausa()  # Retoma para JOGANDO
        self.assertEqual(self.motor.modo, "JOGANDO")  # Confirma retorno ao jogo

    def test_reinicio_preserva_recorde(self) -> None:
        """Verifica se o recorde sobrevive após iniciar uma nova partida."""
        self.motor.iniciar()  # Começa primeira partida
        self.motor.pontuacao = 7  # Simula 7 pontos conquistados
        self.motor._encerrar_partida()  # Encerra a partida gravando o recorde
        self.assertEqual(self.motor.recorde, 7)  # Recorde atualizado para 7
        self.motor.iniciar()  # Inicia segunda partida
        self.assertEqual(self.motor.pontuacao, 0)  # Pontuação atual volta a 0
        self.assertEqual(self.motor.recorde, 7)  # Recorde anterior permanece salvo


# ==============================================================================
# 7. PONTO DE ENTRADA PRINCIPAL (CLI PARA JOGAR OU RODAR TESTES)
# ==============================================================================

def executar_testes() -> int:
    """Executa a suíte de testes unitários e retorna o código de saída."""
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestesVooDoQueroQuero)  # Carrega testes
    executor = unittest.TextTestRunner(verbosity=2)  # Configura saída detalhada no terminal
    resultado = executor.run(suite)  # Roda todos os testes cadastrados
    return 0 if resultado.wasSuccessful() else 1  # Retorna 0 em sucesso ou 1 em falha


def main() -> None:
    """Decide entre executar os testes (--test) ou abrir a janela do jogo."""
    if "--test" in sys.argv:  # Verifica se o usuário pediu a execução dos testes
        sys.exit(executar_testes())  # Roda testes e encerra com código apropriado

    try:  # Tenta abrir a interface gráfica Tkinter
        motor = MotorJogo()  # Instancia o motor lógico da partida
        interface = InterfaceGrafica(motor)  # Cria a janela e o canvas do jogo
        interface.executar()  # Inicia o loop gráfico interativo
    except Exception as erro:  # Trata ambientes sem tela gráfica (ex.: servidor headless)
        print(f"Não foi possível abrir a interface gráfica: {erro}")  # Informa o motivo
        print("Executando os testes automatizados da lógica do jogo...")  # Fallback útil
        sys.exit(executar_testes())  # Roda a suíte de testes como validação


if __name__ == "__main__":  # Garante execução apenas quando rodado diretamente
    main()  # Chama a função principal do programa