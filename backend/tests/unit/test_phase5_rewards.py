"""Pruebas unitarias de las reglas de recompensa, nivel y racha de la Fase 5."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from app.modules.gamification.rewards import (
    LEVEL_XP,
    TASK_GEMS,
    TASK_XP,
    compute_streak,
    level_for,
    local_date,
    session_reward,
    task_reward,
    user_zone,
)

HOY = date(2026, 12, 3)


def test_el_nivel_avanza_cada_cien_puntos_de_experiencia() -> None:
    assert level_for(0) == 1
    assert level_for(LEVEL_XP - 1) == 1
    assert level_for(LEVEL_XP) == 2
    assert level_for(LEVEL_XP * 3 + 1) == 4


def test_la_recompensa_de_tarea_es_fija() -> None:
    reward = task_reward()
    assert reward.xp == TASK_XP == 20
    assert reward.gems == TASK_GEMS == 10


def test_la_sesion_demasiado_corta_no_tiene_recompensa() -> None:
    assert session_reward(0) is None
    assert session_reward(4) is None


def test_la_sesion_premia_por_minuto_neto() -> None:
    reward = session_reward(25)
    assert reward is not None
    assert reward.xp == 50
    assert reward.gems == 25


def test_la_racha_se_conserva_si_la_ultima_actividad_fue_ayer() -> None:
    ayer = HOY - timedelta(days=1)
    assert compute_streak(set(), HOY) == (0, 0)
    assert compute_streak({HOY}, HOY) == (1, 1)
    assert compute_streak({HOY, ayer}, HOY) == (2, 2)
    # Sin actividad hoy, la racha sigue viva mientras no pase el día.
    assert compute_streak({ayer}, HOY) == (1, 1)


def test_la_racha_se_corta_con_un_dia_sin_actividad() -> None:
    hace_tres = HOY - timedelta(days=3)
    assert compute_streak({hace_tres}, HOY) == (0, 1)


def test_la_racha_mas_larga_recuerda_el_mejor_tramo() -> None:
    activos = {
        HOY,
        HOY - timedelta(days=1),
        HOY - timedelta(days=5),
        HOY - timedelta(days=6),
        HOY - timedelta(days=7),
    }
    assert compute_streak(activos, HOY) == (2, 3)


def test_la_fecha_local_usa_la_zona_del_usuario() -> None:
    # 04:00 UTC del 3 de diciembre es todavía el 2 en Monterrey (UTC-6).
    instante = datetime(2026, 12, 3, 4, 0, tzinfo=UTC)
    assert local_date(instante, "America/Monterrey") == date(2026, 12, 2)
    assert local_date(instante, "UTC") == date(2026, 12, 3)


def test_una_zona_invalida_cae_en_utc() -> None:
    assert str(user_zone("No/Existe")) == "UTC"
    assert str(user_zone(None)) == "UTC"
