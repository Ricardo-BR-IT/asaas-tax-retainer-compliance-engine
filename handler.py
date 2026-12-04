import json
import hashlib
import hmac
import re
from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime, timedelta
from urllib.parse import urlparse

# Asaas-Tax-Retainer-Compliance-Engine: Core Domain Logic
# Brazilian Tax/Fintech Math Engine for B2B Compliance

def _to_dec(val: float | str | Decimal) -> Decimal:
    return Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

def calculate_withholding(value: Decimal, regime: str) -> dict:
    """Calculates IRRF (1.5%), CSLL (1.0%), PIS (0.65%), COFINS (3.0%) for B2B."""
    irrf = value * Decimal("0.015") if regime == "lucro_presumido" else Decimal("0.00")
    csll = value * Decimal("0.01")
    pis = value * Decimal("0.0065")
    cofins = value * Decimal("0.03")
    total = irrf + csll + pis + cofins
    return {"irrf": irrf, "csll": csll, "pis": pis, "cofins": cofins, "total_withheld": total}

def execute_action(action: str, payload: dict, tenant_ctx: dict) -> dict:
    """Executes core fiscal and payout logic for Asaas ecosystem."""
    val = _to_dec(payload.get("invoice_value", 0))
    
    if action == "calculate_withholding_tax_liability":
        taxes = calculate_withholding(val, payload.get("tax_regime", "lucro_presumido"))
        return {"status": "success", "gross_value": float(val), "tax_breakdown": {k: float(v) for k, v in taxes.items()}}

    elif action == "generate_net_payout_split":
        taxes = calculate_withholding(val, payload.get("tax_regime", "lucro_presumido"))
        net = val - taxes["total_withheld"]
        return {"net_payout": float(net), "recipient_id": payload.get("split_recipient_id"), "timestamp": datetime.utcnow().isoformat()}

    elif action == "sync_fiscal_compliance_report":
        # Mocking API sync structure for Asaas v3
        token = tenant_ctx.get("access_token")
        return {"synced": bool(token), "report_id": hashlib.sha256(str(val).encode()).hexdigest()[:12]}

    raise ValueError(f"Unsupported action: {action}")

def handle_webhook(event_type: str, payload: dict, tenant_ctx: dict) -> dict:
    """Processes Asaas webhooks with deterministic compliance logic."""
    if event_type in ["PAYMENT_OVERDUE", "invoice.payment_failed"]:
        # Apply Art. 42 CDC: 2% fine + 1% pro-rata interest
        original_val = _to_dec(payload.get("value", 0))
        fine = original_val * Decimal("0.02")
        interest = original_val * Decimal("0.01") * Decimal("0.1") # 10 days proxy
        return {
            "handled": True,
            "event_type": event_type,
            "recalculation": {"fine": float(fine), "interest": float(interest), "new_total": float(original_val + fine + interest)}
        }
    
    return {"handled": False, "event_type": event_type, "message": "No automated action required"}

def verify_asaas_signature(payload_str: str, signature: str, secret: str) -> bool:
    """Verifies HMAC-SHA256 signature for incoming Asaas webhooks."""
    expected = hmac.new(secret.encode(), payload_str.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)

def validate_cnpj(cnpj: str) -> bool:
    """Validates Brazilian CNPJ using Mod-11 algorithm."""
    cnpj = re.sub(r"\D", "", cnpj)
    if len(cnpj) != 14: return False
    
    def calc_digit(s: str) -> int:
        weights = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2] if len(s) == 12 else [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
        sum_val = sum(int(s[i]) * weights[i] for i in range(len(s)))
        res = sum_val % 11
        return 0 if res < 2 else 11 - res

    return int(cnpj[12]) == calc_digit(cnpj[:12]) and int(cnpj[13]) == calc_digit(cnpj[:13])

def generate_pix_crc16(payload: str) -> str:
    """Generates CRC16-CCITT for PIX Copia-e-Cola."""
    crc = 0xFFFF
    for char in payload:
        crc ^= ord(char) << 8
        for _ in range(8):
            if crc & 0x8000: crc = (crc << 1) ^ 0x1021
            else: crc <<= 1
            crc &= 0xFFFF
    return f"{crc:04X}"