package com.lumi.app.features.store

import android.graphics.BitmapFactory
import com.lumi.app.core.components.LumiEmoji
import com.lumi.app.mascot.MascotCelebration
import com.lumi.app.mascot.LumiAnimations
import com.lumi.app.mascot.MascotImage
import com.lumi.app.core.components.LumiIcon
import com.lumi.app.core.components.LumiIconKind
import androidx.compose.foundation.background
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.clickable
import androidx.compose.foundation.Image
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Check
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.sp
import android.widget.Toast
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.viewmodel.compose.viewModel
import com.lumi.app.LumiApp
import com.lumi.app.core.components.LumiBottomBar
import com.lumi.app.core.components.SkeletonList
import com.lumi.app.data.models.store.StoreItemResponse
import com.lumi.app.ui.theme.LumiColors
import androidx.compose.ui.res.stringResource
import com.lumi.app.R
import com.lumi.app.core.i18n.AppText

private data class StoreOffer(
    val emoji: String,
    val title: String,
    val description: String,
    val price: Int? = null,
    val status: String? = null,
    // Id del artÃ­culo en el catÃ¡logo del servidor (null en ofertas informativas)
    val itemId: String? = null,
    // CÃ³digo del avatar cuando la oferta es una imagen recortada de lumi_perfiles
    val avatarCode: String? = null
)

@Composable
fun StoreScreen(
    onNavigate: (String) -> Unit
) {
    val context = LocalContext.current

    val storeViewModel: StoreViewModel = viewModel(
        factory = StoreViewModelFactory(
            LumiApp.container.storeRepository,
            LumiApp.container.progressRepository
        )
    )
    val store by storeViewModel.data.collectAsState()
    val buying by storeViewModel.buying.collectAsState()
    val storeMessage by storeViewModel.message.collectAsState()

    LaunchedEffect(Unit) {
        storeViewModel.load()
    }

    LaunchedEffect(storeMessage) {
        storeMessage?.let {
            Toast.makeText(context, it, Toast.LENGTH_SHORT).show()
            storeViewModel.consumeMessage()
        }
    }

    val gems = store.gems

    var selectedOffer by remember { mutableStateOf<StoreOffer?>(null) }
    val purchased by storeViewModel.purchased.collectAsState()
    var showNoGems by remember { mutableStateOf(false) }

    purchased?.let {
        MascotCelebration(
            animationRes = LumiAnimations.PURCHASE,
            title = it,
            onDismiss = { storeViewModel.consumePurchased() }
        )
    }

    if (showNoGems) {
        MascotCelebration(
            animationRes = LumiAnimations.NO_GEMS,
            title = stringResource(R.string.sin_gemas_suficientes),
            onDismiss = { showNoGems = false }
        )
    }
    val specialOffers = listOf(
        StoreOffer(
            "🌅",
            AppText.get(R.string.recompensa_de_estudio_matutino),
            AppText.get(R.string.completa_una_leccion_entre_las),
            status = "DISPONIBLE"
        ),
        StoreOffer(
            "🌙",
            AppText.get(R.string.recompensa_de_estudio_nocturno),
            AppText.get(R.string.completa_una_leccion_entre_las_2),
            status = "DISPONIBLE"
        )
    )

    // CatÃ¡logo real del servidor, separado por tipo de artÃ­culo
    val catalogOffers = store.items.map { item ->
        val owned = store.inventory[item.id] ?: 0
        StoreOffer(
            emoji = storeEmoji(item),
            title = item.name,
            description = item.description.orEmpty(),
            price = item.priceGems,
            status = if (owned > 0) stringResource(R.string.en_inventario, owned) else null,
            itemId = item.id,
            avatarCode = avatarCodeFor(item)
        ) to item
    }

    val streakItems = catalogOffers.filter { isStreakItem(it.second) }.map { it.first }
    val avatarOffers = catalogOffers.filter { it.first.avatarCode != null }.map { it.first }
    val boosters = catalogOffers
        .filterNot { isStreakItem(it.second) || it.first.avatarCode != null }
        .map { it.first }

    Scaffold(
        containerColor = LumiColors.Cream,
        bottomBar = {
            LumiBottomBar(
                selectedRoute = "store",
                onItemSelected = onNavigate
            )
        }
    ) { innerPadding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .background(LumiColors.Cream)
                .padding(innerPadding)
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 16.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(20.dp)
        ) {
            // ENCABEZADO
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Text(
                    text = stringResource(R.string.tienda),
                    fontSize = 26.sp,
                    fontWeight = FontWeight.Bold,
                    color = LumiColors.Dark,
                    modifier = Modifier.weight(1f)
                )
                MascotImage(LumiAnimations.STORE, 84.dp)
                Spacer(modifier = Modifier.width(10.dp))
                Row(verticalAlignment = Alignment.CenterVertically) {
                    LumiIcon(LumiIconKind.Gem, size = 24.dp)
                    Spacer(modifier = Modifier.width(5.dp))
                    Text(
                        text = gems.toString(),
                        fontSize = 16.sp,
                        fontWeight = FontWeight.Bold,
                        color = LumiColors.Dark
                    )
                }
            }

            // OFERTAS ESPECIALES
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                StoreSectionHeading(stringResource(R.string.ofertas_especiales))
                specialOffers.forEach { offer ->
                    SpecialOfferCard(offer = offer)
                }
            }

            // DÃAS DE RACHA
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                StoreSectionHeading(stringResource(R.string.dias_de_racha_2))
                if (streakItems.isEmpty()) EmptyStoreText(store.loaded)
                streakItems.forEach { offer ->
                    StoreItemRow(
                        offer = offer,
                        onClick = { selectedOffer = offer }
                    )
                }
            }

            // AVATARES
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                StoreSectionHeading(stringResource(R.string.avatares_tienda))
                if (avatarOffers.isEmpty()) EmptyStoreText(store.loaded)
                avatarOffers.chunked(3).forEach { rowOffers ->
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(10.dp)
                    ) {
                        rowOffers.forEach { offer ->
                            AvatarTile(
                                offer = offer,
                                onClick = { selectedOffer = offer },
                                modifier = Modifier.weight(1f)
                            )
                        }
                        repeat(3 - rowOffers.size) {
                            Spacer(modifier = Modifier.weight(1f))
                        }
                    }
                }
            }

            // POTENCIADORES
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                StoreSectionHeading(stringResource(R.string.potenciadores))
                if (boosters.isEmpty()) EmptyStoreText(store.loaded)
                boosters.forEach { offer ->
                    StoreItemRow(
                        offer = offer,
                        onClick = { selectedOffer = offer }
                    )
                }
            }

            Spacer(modifier = Modifier.height(4.dp))
        }
    }

    selectedOffer?.let { offer ->
        AlertDialog(
            onDismissRequest = { selectedOffer = null },
            containerColor = LumiColors.White,
            title = {
                Text(offer.title, color = LumiColors.Dark, fontWeight = FontWeight.Bold)
            },
            text = {
                Text(
                    text = buildString {
                        append(offer.description)
                        offer.price?.let { append(AppText.get(R.string.n_nprecio_gemas, it)) }
                    },
                    color = LumiColors.Dark
                )
            },
            confirmButton = {
                TextButton(
                    onClick = {
                        val purchasable = store.items.firstOrNull { it.id == offer.itemId }
                        if (purchasable != null) {
                            if (gems >= purchasable.priceGems) {
                                storeViewModel.purchase(purchasable)
                            } else {
                                showNoGems = true
                            }
                        }
                        selectedOffer = null
                    },
                    enabled = offer.itemId == null || (!buying && offer.price != null)
                ) {
                    Text(
                        if (offer.itemId == null) stringResource(R.string.entendido) else stringResource(R.string.canjear),
                        color = LumiColors.YellowStrong,
                        fontWeight = FontWeight.Bold
                    )
                }
            },
            dismissButton = {
                TextButton(onClick = { selectedOffer = null }) {
                    Text(stringResource(R.string.cerrar), color = LumiColors.Dark)
                }
            }
        )
    }
}

@Composable
private fun StoreSectionHeading(
    title: String,
    subtitle: String? = null
) {
    Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
        Text(
            text = title,
            fontSize = 19.sp,
            fontWeight = FontWeight.Bold,
            color = LumiColors.Dark
        )
        subtitle?.let {
            Text(
                text = it,
                fontSize = 12.sp,
                color = LumiColors.Dark.copy(alpha = 0.7f)
            )
        }
    }
}

@Composable
private fun StoreOfferIcon(offer: StoreOffer, emojiSize: Dp) {
    val context = LocalContext.current
    offer.avatarCode?.let { code ->
        val resourceId = remember(code) {
            context.resources.getIdentifier(code, "drawable", context.packageName)
        }
        if (resourceId != 0) {
            Image(
                painter = painterResource(resourceId),
                contentDescription = null,
                contentScale = ContentScale.Crop,
                modifier = Modifier.fillMaxSize()
            )
            return
        }
    }

    LumiEmoji(offer.emoji, size = emojiSize)
}

@Composable
private fun SpecialOfferCard(offer: StoreOffer) {
    Card(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(18.dp),
        colors = CardDefaults.cardColors(containerColor = LumiColors.White)
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(13.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Box(
                modifier = Modifier
                    .size(54.dp)
                    .clip(RoundedCornerShape(12.dp))
                    .background(LumiColors.Cream),
                contentAlignment = Alignment.Center
            ) {
                StoreOfferIcon(offer, emojiSize = 34.dp)
            }
            Spacer(modifier = Modifier.width(12.dp))
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    offer.title,
                    fontSize = 14.sp,
                    fontWeight = FontWeight.Bold,
                    color = LumiColors.Dark
                )
                Spacer(modifier = Modifier.height(3.dp))
                Text(
                    offer.description,
                    fontSize = 11.sp,
                    color = LumiColors.Dark.copy(alpha = 0.72f)
                )
                Spacer(modifier = Modifier.height(7.dp))
                Text(
                    offer.status ?: "DISPONIBLE",
                    fontSize = 10.sp,
                    fontWeight = FontWeight.Bold,
                    color = LumiColors.YellowStrong
                )
            }
        }
    }
}

@Composable
private fun AvatarTile(
    offer: StoreOffer,
    onClick: () -> Unit,
    modifier: Modifier = Modifier
) {
    Card(
        modifier = modifier.clickable(onClick = onClick),
        shape = RoundedCornerShape(18.dp),
        colors = CardDefaults.cardColors(containerColor = LumiColors.White)
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(8.dp),
            horizontalAlignment = Alignment.CenterHorizontally
        ) {
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .aspectRatio(1f)
                    .clip(RoundedCornerShape(14.dp))
                    .background(LumiColors.Cream),
                contentAlignment = Alignment.Center
            ) {
                StoreOfferIcon(offer, emojiSize = 36.dp)
            }
            Spacer(modifier = Modifier.height(6.dp))
            Text(
                offer.title,
                fontSize = 11.sp,
                fontWeight = FontWeight.Bold,
                color = LumiColors.Dark,
                textAlign = androidx.compose.ui.text.style.TextAlign.Center,
                maxLines = 2,
                minLines = 2
            )
            Spacer(modifier = Modifier.height(2.dp))
            Text(
                offer.status ?: (offer.price?.let { stringResource(R.string.gemas_2, it) } ?: "DISPONIBLE"),
                fontSize = 10.sp,
                fontWeight = FontWeight.Bold,
                color = LumiColors.YellowStrong,
                textAlign = androidx.compose.ui.text.style.TextAlign.Center
            )
        }
    }
}

@Composable
private fun StoreItemRow(
    offer: StoreOffer,
    onClick: () -> Unit
) {
    Card(
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick),
        shape = RoundedCornerShape(18.dp),
        colors = CardDefaults.cardColors(containerColor = LumiColors.White)
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(13.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Box(
                modifier = Modifier
                    .size(54.dp)
                    .clip(RoundedCornerShape(14.dp))
                    .background(LumiColors.Cream),
                contentAlignment = Alignment.Center
            ) {
                StoreOfferIcon(offer, emojiSize = 36.dp)
            }
            Spacer(modifier = Modifier.width(12.dp))
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    offer.title,
                    fontSize = 14.sp,
                    fontWeight = FontWeight.Bold,
                    color = LumiColors.Dark
                )
                Spacer(modifier = Modifier.height(3.dp))
                Text(
                    offer.description,
                    fontSize = 11.sp,
                    color = LumiColors.Dark.copy(alpha = 0.72f)
                )
                Spacer(modifier = Modifier.height(6.dp))
                Text(
                    offer.status ?: (offer.price?.let { stringResource(R.string.gemas_2, it) } ?: "DISPONIBLE"),
                    fontSize = 10.sp,
                    fontWeight = FontWeight.Bold,
                    color = LumiColors.YellowStrong
                )
            }
        }
    }
}

internal fun isStreakItem(item: StoreItemResponse): Boolean {
    val text = "${item.type.orEmpty()} ${item.name}".lowercase()
    return "streak" in text || "racha" in text || "protector" in text
}

private val AVATAR_CODES_BY_ID = mapOf(
    "11111111-1111-4111-8111-000000000100" to "avatar_default",
    "11111111-1111-4111-8111-000000000101" to "avatar_fiesta",
    "11111111-1111-4111-8111-000000000102" to "avatar_lentes_sol",
    "11111111-1111-4111-8111-000000000103" to "avatar_audifonos",
    "11111111-1111-4111-8111-000000000104" to "avatar_gorro",
    "11111111-1111-4111-8111-000000000105" to "avatar_detective",
    "11111111-1111-4111-8111-000000000106" to "avatar_gorra",
    "11111111-1111-4111-8111-000000000107" to "avatar_mono",
    "11111111-1111-4111-8111-000000000108" to "avatar_pirata",
    "11111111-1111-4111-8111-000000000109" to "avatar_lentes_redondos",
    "11111111-1111-4111-8111-000000000110" to "avatar_primeros_pasos"
)

private val AVATAR_CODES_BY_NAME = mapOf(
    "lumi de fiesta" to "avatar_fiesta",
    "lumi con lentes de sol" to "avatar_lentes_sol",
    "lumi con audifonos" to "avatar_audifonos",
    "lumi con gorro" to "avatar_gorro",
    "lumi detective" to "avatar_detective",
    "lumi con gorra" to "avatar_gorra",
    "lumi con moño" to "avatar_mono",
    "lumi con mono" to "avatar_mono",
    "lumi pirata" to "avatar_pirata",
    "lumi con lentes redondos" to "avatar_lentes_redondos"
)

// Código de avatar a partir del id del artículo (sirve también para los avatares de regalo,
// que no salen en el catálogo de la tienda)
internal fun avatarCodeForId(itemId: String?): String? =
    itemId?.let { AVATAR_CODES_BY_ID[it.lowercase()] }

// Código del avatar: por código del servidor o, si no viene, por el nombre del artículo
internal fun avatarCodeFor(item: StoreItemResponse): String? {
    item.code?.takeIf { it.startsWith("avatar_") }?.let { return it }
    AVATAR_CODES_BY_ID[item.id.lowercase()]?.let { return it }
    val name = java.text.Normalizer.normalize(item.name.lowercase().trim(), java.text.Normalizer.Form.NFD)
        .replace("\\p{Mn}+".toRegex(), "")
        .replace("ñ", "n")
    val byName = AVATAR_CODES_BY_NAME[name] ?: AVATAR_CODES_BY_NAME[item.name.lowercase().trim()]
    return byName
}

private fun storeEmoji(item: StoreItemResponse): String {
    if (avatarCodeFor(item) != null) {
        return when (avatarCodeFor(item)) {
            "avatar_fiesta" -> "🎉"
            "avatar_lentes_sol" -> "😎"
            "avatar_audifonos" -> "🎧"
            "avatar_gorro" -> "🧢"
            "avatar_detective" -> "🕵️"
            "avatar_gorra" -> "🚀"
            "avatar_mono" -> "🎀"
            "avatar_pirata" -> "🏴‍☠️"
            "avatar_lentes_redondos" -> "🤓"
            else -> "👩🏻‍💻"
        }
    }
    val text = "${item.type.orEmpty()} ${item.name}".lowercase()
    return when {
        isStreakItem(item) -> "🛡️"
        "xp" in text || "boost" in text || "multiplic" in text -> "🧪"
        "time" in text || "tiempo" in text -> "⏱️"
        else -> "🧪"
    }
}

@Composable
private fun EmptyStoreText(loaded: Boolean) {
    if (loaded) {
        Text(
            text = stringResource(R.string.no_hay_articulos_disponibles_por),
            fontSize = 13.sp,
            color = LumiColors.Dark.copy(alpha = 0.65f)
        )
    } else {
        SkeletonList(count = 2)
    }
}
