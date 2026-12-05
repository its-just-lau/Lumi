package com.lumi.app.core.components

import java.time.LocalTime
import org.junit.Assert.assertEquals
import org.junit.Test

/** Pruebas de las conversiones del selector de hora de los avisos. */
class LumiTimePickerTest {

    @Test
    fun `los minutos se bajan al multiplo de cinco anterior`() {
        assertEquals(LocalTime.of(14, 25), redondearACinco(LocalTime.of(14, 27)))
        assertEquals(LocalTime.of(14, 55), redondearACinco(LocalTime.of(14, 59)))
        assertEquals(LocalTime.of(14, 30), redondearACinco(LocalTime.of(14, 30)))
        assertEquals(LocalTime.of(0, 0), redondearACinco(LocalTime.of(0, 4, 59)))
    }

    @Test
    fun `la hora de doce usa doce para el mediodia y la medianoche`() {
        assertEquals(12 to true, horaDeDoce(LocalTime.NOON))
        assertEquals(12 to false, horaDeDoce(LocalTime.MIDNIGHT))
        assertEquals(1 to true, horaDeDoce(LocalTime.of(13, 5)))
        assertEquals(9 to false, horaDeDoce(LocalTime.of(9, 0)))
    }

    @Test
    fun `vuelve a veinticuatro horas sin perder el mediodia`() {
        assertEquals(LocalTime.of(0, 0), horaDeVeinticuatro(12, 0, false))
        assertEquals(LocalTime.of(12, 0), horaDeVeinticuatro(12, 0, true))
        assertEquals(LocalTime.of(13, 5), horaDeVeinticuatro(1, 5, true))
        assertEquals(LocalTime.of(9, 55), horaDeVeinticuatro(9, 55, false))
    }
}
