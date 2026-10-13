package com.acme.core

import kotlin.test.Test
import kotlin.test.assertEquals

class InvoiceTest {
    @Test
    fun sumsCents() = assertEquals(300L, total(listOf(Invoice("a", 100), Invoice("b", 200))))
}
