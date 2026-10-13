package com.acme.core

/** 금액은 정수 센트로만 다룬다. */
data class Invoice(val id: String, val amountCents: Long)

fun total(invoices: List<Invoice>): Long = invoices.sumOf { it.amountCents }
