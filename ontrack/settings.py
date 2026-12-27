"""Opções do volante que aparecem na tela e entram nos perfis.

Faixas e valores padrão conferidos no firmware OpenFFBoard v1.17
(Axis.cpp, EffectsCalculator.cpp, TMC4671.cpp).
"""

from dataclasses import dataclass, field
from typing import Callable

SLIDER, TOGGLE, CHOICE = "slider", "toggle", "choice"


@dataclass
class Param:
    cls: str
    cmd: str
    label: str
    help: str = ""
    min: int = 0
    max: int = 255
    step: int = 1
    default: int | None = None
    kind: str = SLIDER
    fmt: Callable[[int, dict], str] | None = None
    choices: list[tuple[str, int]] = field(default_factory=list)
    instance: int = 0
    in_profile: bool = True
    presets: list[int] = field(default_factory=list)
    # Opção só fica ativa quando isto devolve True (recebe os valores atuais por chave)
    enabled_if: Callable[[dict], bool] | None = None
    # Escolha que só alguns firmwares têm: recebe o valor dela e os dados do equipamento
    choice_if: Callable[[int, dict], bool] | None = None

    @property
    def key(self) -> str:
        return f"{self.cls}.{self.instance}.{self.cmd}"

    def text(self, value: int, ctx: dict) -> str:
        if self.fmt:
            return self.fmt(value, ctx)
        if self.kind == CHOICE:
            for label, v in self.choices:
                if v == value:
                    return label
        return str(value)


def pct(maximum: int) -> Callable[[int, dict], str]:
    return lambda v, ctx: f"{v / maximum * 100:.0f}%"


def _power(v: int, ctx: dict) -> str:
    text = f"{v / 32767 * 100:.0f}%"
    iscale = ctx.get("iscale")
    if iscale:
        text += f"  ·  {v * iscale:.1f} A"
    return text


def _degrees(v: int, ctx: dict) -> str:
    return f"{v}°"


def _maxspeed(v: int, ctx: dict) -> str:
    return "Desligado" if v == 0 else f"{v} °/s"


def _cf_freq(v: int, ctx: dict) -> str:
    return "Desligado" if v >= 500 else f"{v} Hz"


def _hz(v: int, ctx: dict) -> str:
    return f"{v} Hz"


def _q(v: int, ctx: dict) -> str:
    return f"{v / 100:.2f}"


def _expo(v: int, ctx: dict) -> str:
    if v == 0:
        return "Linear"
    scale = ctx.get("exposcale") or 50
    f = abs(v) / scale
    exp = 1 + f if v > 0 else 1 / (1 + f)
    return f"x^{exp:.2f}"


FILTER_PROFILE = "fx.0.filterProfile_id"
TORQUE_FILTER = "tmc.0.trqbq_mode"

# Força e rotação
POWER = Param("axis", "power", "Força máxima",
              "Torque total do motor. Tudo o que o volante faz é limitado por aqui.",
              0, 32767, 100, 5000, fmt=_power)
DEGREES = Param("axis", "degrees", "Rotação",
                "Ângulo total de batente a batente.",
                90, 2520, 10, 900, fmt=_degrees, presets=[360, 540, 900, 1080])
FXRATIO = Param("axis", "fxratio", "Força dos efeitos do jogo",
                "Quanto da força máxima o jogo pode usar. O resto fica de reserva para o batente.",
                102, 255, 1, 204, fmt=pct(255))
ESGAIN = Param("axis", "esgain", "Rigidez do batente",
               "Quanto o volante resiste ao passar do fim da rotação.",
               0, 255, 1, 127, fmt=pct(255))
MAXSPEED = Param("axis", "maxspeed", "Limite de velocidade",
                 "Freia o volante se girar rápido demais. 0 desliga.",
                 0, 3000, 10, 0, fmt=_maxspeed)
EXPO = Param("axis", "expo", "Curva de força",
             "Negativo realça forças fracas, positivo realça as fortes.",
             -127, 127, 1, 0, fmt=_expo)
INVERT = Param("axis", "invert", "Inverter direção",
               "Troca o sentido do eixo e da força.", 0, 1, 1, 0, kind=TOGGLE)

# Efeitos do próprio volante (sempre ativos, mesmo sem jogo)
IDLESPRING = Param("axis", "idlespring", "Mola sem jogo",
                   "Centraliza o volante quando nenhum jogo está mandando força.",
                   0, 255, 1, 127, fmt=pct(255))
AXISDAMPER = Param("axis", "axisdamper", "Amortecimento",
                   "Resistência proporcional à velocidade. Deixa o volante mais \"pesado\" e estável.",
                   0, 255, 1, 30, fmt=pct(255))
AXISFRICTION = Param("axis", "axisfriction", "Atrito",
                     "Resistência constante ao girar, como uma direção mecânica.",
                     0, 255, 1, 0, fmt=pct(255))
AXISINERTIA = Param("axis", "axisinertia", "Inércia",
                    "Simula um aro mais pesado, que demora a acelerar e a parar.",
                    0, 255, 1, 0, fmt=pct(255))

# Ganho dos efeitos que o jogo manda
FX_SPRING = Param("fx", "spring", "Mola do jogo", "Ganho do efeito de mola enviado pelo jogo.",
                  0, 255, 1, 64, fmt=pct(255))
FX_DAMPER = Param("fx", "damper", "Amortecimento do jogo", "Ganho do amortecimento enviado pelo jogo.",
                  0, 255, 1, 64, fmt=pct(255))
FX_FRICTION = Param("fx", "friction", "Atrito do jogo", "Ganho do atrito enviado pelo jogo.",
                    0, 255, 1, 254, fmt=pct(255))
FX_INERTIA = Param("fx", "inertia", "Inércia do jogo", "Ganho da inércia enviada pelo jogo.",
                   0, 255, 1, 127, fmt=pct(255))
FX_RAMPUP = Param("fx", "frictionPctSpeedToRampup", "Suavização do atrito",
                  "Faixa de velocidade em que o atrito entra aos poucos. Evita tranco ao sair do parado.",
                  0, 100, 1, 25, fmt=lambda v, c: f"{v}%")

# Filtros
CF_FREQ = Param("fx", "filterCfFreq", "Filtro da força constante",
                "Corta ruído e vibração da força principal do jogo. Mais baixo = mais suave, menos detalhe.",
                10, 500, 5, 500, fmt=_cf_freq)
CF_Q = Param("fx", "filterCfQ", "Ressonância (Q) da força constante",
             "Formato do filtro. 0,70 é neutro.", 1, 80, 1, 70, fmt=_q,
             enabled_if=lambda values: values.get(CF_FREQ.key, 500) < 500)
FILTER_PROFILE_P = Param("fx", "filterProfile_id", "Filtros dos efeitos condicionais",
                         "Use o padrão do firmware ou ajuste os filtros de amortecimento, atrito e inércia.",
                         0, 1, 1, 0, kind=CHOICE, choices=[("Padrão", 0), ("Personalizado", 1)])
def _custom(values: dict) -> bool:
    return values.get(FILTER_PROFILE) == 1


def _trq_on(values: dict) -> bool:
    return values.get(TORQUE_FILTER, 0) != 0


DAMPER_F = Param("fx", "damper_f", "Amortecimento · frequência", "", 1, 500, 1, 30, fmt=_hz, enabled_if=_custom)
DAMPER_Q = Param("fx", "damper_q", "Amortecimento · Q", "", 1, 127, 1, 40, fmt=_q, enabled_if=_custom)
FRICTION_F = Param("fx", "friction_f", "Atrito · frequência", "", 1, 500, 1, 50, fmt=_hz, enabled_if=_custom)
FRICTION_Q = Param("fx", "friction_q", "Atrito · Q", "", 1, 127, 1, 20, fmt=_q, enabled_if=_custom)
INERTIA_F = Param("fx", "inertia_f", "Inércia · frequência", "", 1, 500, 1, 15, fmt=_hz, enabled_if=_custom)
INERTIA_Q = Param("fx", "inertia_q", "Inércia · Q", "", 1, 127, 1, 20, fmt=_q, enabled_if=_custom)

TRQ_MODE = Param("tmc", "trqbq_mode", "Filtro de torque do motor",
                 "Filtro aplicado direto no driver TMC4671.",
                 0, 3, 1, None, kind=CHOICE,
                 choices=[("Desligado", 0), ("Passa-baixa", 1), ("Notch", 2), ("Pico", 3)])
TRQ_F = Param("tmc", "trqbq_f", "Filtro de torque · frequência", "", 1, 1000, 5, None, fmt=_hz, enabled_if=_trq_on)
TRQ_Q = Param("tmc", "trqbq_q", "Filtro de torque · Q", "", 0, 127, 1, None, fmt=_q, enabled_if=_trq_on)

FORCE_PAGE = [POWER, DEGREES, FXRATIO, ESGAIN, MAXSPEED, EXPO, INVERT]
WHEEL_FX = [IDLESPRING, AXISDAMPER, AXISFRICTION, AXISINERTIA]
GAME_FX = [FX_SPRING, FX_DAMPER, FX_FRICTION, FX_INERTIA, FX_RAMPUP]
CF_FILTER = [CF_FREQ, CF_Q]
COND_FILTER = [FILTER_PROFILE_P, DAMPER_F, DAMPER_Q, FRICTION_F, FRICTION_Q, INERTIA_F, INERTIA_Q]
TMC_FILTER = [TRQ_MODE, TRQ_F, TRQ_Q]

# Ordem em que um perfil é aplicado: o perfil de filtro vem antes das frequências dele.
ALL = [*CF_FILTER, *COND_FILTER, *GAME_FX, *TMC_FILTER, *FORCE_PAGE, *WHEEL_FX]
BY_KEY = {p.key: p for p in ALL}
