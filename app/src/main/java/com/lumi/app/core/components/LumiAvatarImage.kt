package com.lumi.app.core.components

import android.graphics.BitmapFactory
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import com.lumi.app.R

private val PROFILE_SHEET_POSITIONS = mapOf(
    "avatar_fiesta" to (0 to 0),
    "avatar_lentes_sol" to (1 to 0),
    "avatar_audifonos" to (2 to 0),
    "avatar_gorro" to (0 to 1),
    "avatar_detective" to (1 to 1),
    "avatar_gorra" to (2 to 1),
    "avatar_mono" to (0 to 2),
    "avatar_pirata" to (1 to 2),
    "avatar_lentes_redondos" to (2 to 2)
)

/** Muestra un avatar por código, recortando la hoja de perfiles cuando corresponde. */
@Composable
fun LumiAvatarImage(
    code: String,
    size: Dp,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val imageModifier = modifier
        .size(size)
        .clip(CircleShape)

    PROFILE_SHEET_POSITIONS[code]?.let { (column, row) ->
        val sheet = remember {
            BitmapFactory.decodeResource(
                context.resources,
                R.drawable.lumi_perfiles
            ).asImageBitmap()
        }
        Canvas(modifier = imageModifier) {
            val cellSize = sheet.width / 3
            drawImage(
                image = sheet,
                srcOffset = IntOffset(column * cellSize, row * cellSize),
                srcSize = IntSize(cellSize, cellSize),
                dstSize = IntSize(this.size.width.toInt(), this.size.height.toInt())
            )
        }
        return
    }

    val resourceId = context.resources
        .getIdentifier(code, "drawable", context.packageName)
    if (resourceId != 0) {
        Image(
            painter = painterResource(resourceId),
            contentDescription = null,
            contentScale = ContentScale.Crop,
            modifier = imageModifier
        )
    }
}
