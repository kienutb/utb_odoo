from decimal import Decimal, ROUND_HALF_UP


def quantize_money(amount_dec: Decimal, decimal_places: int) -> Decimal:
    """Làm tròn số tiền theo chuẩn ROUND_HALF_UP tới `decimal_places` chữ số thập phân."""
    quant = Decimal('1') if decimal_places == 0 else Decimal('1').scaleb(-decimal_places)
    return amount_dec.quantize(quant, rounding=ROUND_HALF_UP)


def compute_discount_from_gross(
    gross_dec: Decimal,
    decimal_places: int,
    discount_type=None,
    discount_percent=0.0,
    discount_amount=0.0,
    max_discount_amount=0.0,
    already_used_discount=0.0,
):
    """Tính miễn giảm và số tiền thực thu từ `gross_dec` đã làm tròn."""
    gross = quantize_money(gross_dec, decimal_places)
    used = quantize_money(Decimal(str(already_used_discount or 0)), decimal_places)
    disc = Decimal('0')
    if discount_type == 'percent' and discount_percent:
        raw_disc = quantize_money(
            gross * Decimal(str(discount_percent)) / Decimal('100'),
            decimal_places,
        )
        if max_discount_amount and Decimal(str(max_discount_amount)) > 0:
            cap = quantize_money(Decimal(str(max_discount_amount)), decimal_places)
            cap_left = max(Decimal('0'), cap - used)
            disc = min(raw_disc, cap_left, gross)
        else:
            disc = min(raw_disc, gross)
    elif discount_type == 'fixed_amount' and discount_amount:
        cap = quantize_money(Decimal(str(discount_amount)), decimal_places)
        cap_left = max(Decimal('0'), cap - used)
        disc = min(cap_left, gross)
    disc = quantize_money(min(max(disc, Decimal('0')), gross), decimal_places)
    net = quantize_money(gross - disc, decimal_places)
    return {
        'gross_amount': float(gross),
        'discount_amount': float(disc),
        'net_amount': float(net),
    }


def compute_tuition_amounts(
    credits_snapshot,
    unit_price,
    multiplier,
    decimal_places,
    discount_type=None,
    discount_percent=0.0,
    discount_amount=0.0,
    max_discount_amount=0.0,
    already_used_discount=0.0,
):
    """Tính gross, discount và net bằng Decimal (ROUND_HALF_UP)."""
    gross = quantize_money(
        Decimal(str(credits_snapshot)) * Decimal(str(unit_price)) * Decimal(str(multiplier)),
        decimal_places,
    )
    return compute_discount_from_gross(
        gross,
        decimal_places,
        discount_type=discount_type,
        discount_percent=discount_percent,
        discount_amount=discount_amount,
        max_discount_amount=max_discount_amount,
        already_used_discount=already_used_discount,
    )
