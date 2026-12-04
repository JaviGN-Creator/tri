"""Amazon.es product page parsing (strings as extract.js returns them from real pages, 2026-12-04)."""
from tri.modules.amazon_pages import parsers as p

RAW = {
    "url": "https://www.amazon.es/dp/B0CDCL38KZ?th=1", "captcha": False, "not_found": False,
    "title": "Tapo C200P2 - Cámara de Vigilancia WiFi Interior 360º, 1080p, Detección IA",
    "price": "49,99€", "list_price": "59,99€", "list_price_label": "Precio recomendado: 59,99€ 59,99€",
    "savings": "-17 %", "unit_price": "( 25,00€ 25,00€ / unidad)",
    "availability": 'En stock {"isInternal":false,"merchantId":"A1AT7YVPFBWXBL"}',
    "has_add_to_cart": True, "see_all_buying_options": False,
    "buybox_seller": "Amazon", "buybox_seller_id": "A1AT7YVPFBWXBL", "buybox_ships_from": None,
    "other_offers": "Nueva & De segunda mano (13) desde 47,99€ 47 , 99€ Envío GRATIS en tu primer pedido elegible.",
    "bought_last_month": "2 mil+ comprados el mes pasado",
    "bullets": ["【FHD 1080P】 ...", "【Visión nocturna】 ..."], "description": None,
    "has_aplus": True, "has_brand_story": True, "image_count": 7, "video_count": 0,
    "details": {"Marca": "Tapo", "Número de modelo": "Tapo C200P2",
                "Clasificación en los más vendidos de Amazon":
                    "nº16 en Electrónica (Ver el Top 100 en Electrónica) nº2 en Cámaras de vigilancia"},
    "sales_rank_text": "nº16 en Electrónica (Ver el Top 100 en Electrónica) nº2 en Cámaras de vigilancia",
    "rating": "4,6 de 5 estrellas", "rating_count": "(159.360)",
    "histogram": ["5 estrellas 78%", "4 estrellas 14%", "3 estrellas 4%", "2 estrellas 1%", "1 estrella 3%"],
    "reviews": [
        {"id": "R16EJAO6NNWGEN", "rating": "5 de 5 estrellas", "title": "Funciona bien",
         "date": "Reseñado en España el 22 de octubre de 2026", "verified": True,
         "helpful": "A 2 personas les ha parecido útil", "variant": "Set name: C200 Compra verificada",
         "body": "Perfecta.", "translated": False},
        {"id": "R17CJ6NTCZYNB8", "rating": "4 de 5 estrellas", "title": "Wrong plug",
         "date": "Revisado en Irlanda el 9 de agosto de 2025", "verified": True,
         "helpful": "A una persona le pareció útil", "body": "Good quality", "translated": True},
        {"id": "RX", "date": "Reseñado en el Reino Unido el 19 de agosto de 2026"},
    ],
}


def test_numbers():
    assert p.price("1.039,94 €") == 1039.94
    assert p.price("49,99 € con un ahorro del 17 %") == 49.99
    assert p.price(None) is None and p.price("Ver opciones") is None
    assert p.rating("4,3 de 5 estrellas") == 4.3
    assert p.count("(159.360)") == 159360 and p.count("2 mil+ comprados") == 2000
    assert p.other_offers("Nuevos (13) desde 927,99€ 927 , 99€") == (13, 927.99, "Nuevos")
    assert p.other_offers(None) == (None, None, None)
    assert p.seller_rating("La puntuación del vendedor es 4.5 de 5 estrellas (4562 calificaciones) 85 % positivas") \
        == (4.5, 4562, 85)
    assert p.seller_rating("Nuevo vendedor") == (None, None, None)


def test_histogram_aria_labels():
    assert p.histogram(["Un 58 por ciento de las reseñas tienen 5 estrellas",
                        "Un 0 por ciento de las reseñas tienen 3 estrellas"]) == {"5": 58, "3": 0}


def test_page():
    d = p.parse_page(RAW)
    assert d["price"] == 49.99 and d["list_price"] == 59.99 and d["list_price_type"] == "recommended"
    assert d["availability"] == "En stock" and d["availability_status"] == "in_stock"
    assert d["has_buybox"] and d["sold_by_amazon"] and d["buybox_ships_from"] == "Amazon"
    assert d["other_offers_count"] == 13 and d["other_offers_from"] == 47.99
    assert d["rating"] == 4.6 and d["rating_count"] == 159360
    assert d["rating_histogram"] == {"5": 78, "4": 14, "3": 4, "2": 1, "1": 3}
    assert d["sales_rank"] == 16 and d["sales_rank_category"] == "Electrónica"
    assert d["sales_ranks"][1] == {"rank": 2, "category": "Cámaras de vigilancia"}
    assert d["bullet_count"] == 2 and d["description_chars"] == 0 and d["has_aplus"]
    assert d["model_number"] == "Tapo C200P2" and d["brand"] == "Tapo" and d["bought_last_month"] == 2000


def test_no_buybox_and_out_of_stock():
    d = p.parse_page({"availability": "Agotado temporalmente.", "has_add_to_cart": False,
                      "see_all_buying_options": True, "buybox_seller": "X"})
    assert d["availability_status"] == "out_of_stock" and not d["has_buybox"] and d["buybox_seller"] is None
    assert d["price"] is None and d["rating"] is None   # not shown -> NULL, never guessed


def test_third_party_buybox():
    d = p.parse_page({"has_add_to_cart": True, "price": "927,99€", "buybox_seller": "TP-Link España Oficial",
                      "buybox_seller_id": "A3PETVL2VD28UK", "buybox_ships_from": "Envío desde Amazon"})
    assert d["buybox_seller"] == "TP-Link España Oficial" and d["sold_by_amazon"] is False
    assert d["buybox_ships_from"] == "Amazon"


def test_reviews():
    r = p.parse_reviews(RAW)
    assert r[0]["review_date"] == "2026-10-22" and r[0]["country"] == "España" and r[0]["helpful_votes"] == 2
    assert r[0]["variant"] == "Set name: C200" and r[0]["rating"] == 5
    assert r[1]["country"] == "Irlanda" and r[1]["helpful_votes"] == 1 and r[1]["translated"]
    assert r[2]["country"] == "Reino Unido" and r[2]["review_date"] == "2026-08-19"
    assert "author" not in r[0]   # reviewer names are not stored


def test_offers():
    raw = {"offers": [
        {"position": 0, "pinned": True, "price": "49,99 € con un ahorro del 17 %", "condition": "Nuevo",
         "ships_from": "Amazon", "seller": "Amazon", "seller_id": None, "fba": True},
        {"position": 1, "pinned": False, "price": "47,99 €", "condition": "De 2ª mano - Muy bueno",
         "seller": "BIT-electronix", "seller_id": "A38TO589QRROCS", "fba": False,
         "seller_rating": "La puntuación del vendedor es 2 de 5 estrellas (183 calificaciones) 26 % positivas"}]}
    o = p.parse_offers(raw, {"buybox_seller_id": "A1AT7YVPFBWXBL"})
    assert o[0]["is_buybox"] and o[0]["seller_id"] == "A1AT7YVPFBWXBL" and o[0]["price"] == 49.99
    assert o[1]["seller_rating"] == 2 and o[1]["seller_ratings_count"] == 183 and o[1]["seller_positive_pct"] == 26
