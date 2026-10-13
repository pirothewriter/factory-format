package com.acme.api

import com.acme.core.Invoice
import com.acme.core.total

fun main() {
    println(total(listOf(Invoice("demo", 1500))))
}
