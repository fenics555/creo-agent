package io.github.dovecoteescapee.byedpi.strategy

// fennotkvn

data class Strategy(
    val id: String,
    val engine: String,
    val priority: Int,
    val args: List<String>,
)
