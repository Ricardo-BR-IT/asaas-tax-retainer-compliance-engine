import pytest
import json
from datetime import datetime
from decimal import Decimal
from handler import execute_action, handle_webhook

@pytest.fixture
def tenant_context():
    """Provides a standard tenant context for authenticated actions."""
    return {
        "tenant_id": "tenant_99",
        "access_token": "asaas_prod_6677889900",
        "environment": "production"
    }

@pytest.fixture
def sample_payload():
    """Standard B2B payload as defined in requirements."""
    return {
        "invoice_value": 5000.0,
        "tax_regime": "lucro_presumido",
        "service_code": "1.07",
        "apply_irrf": True,
        "apply_csll_pis_cofins": True,
        "split_recipient_id": "cus_000123456789",
        "is_deductible": False
    }

def test_calculate_withholding_tax_liability_standard(sample_payload, tenant_context):
    """
    Test 1: Verifies primary tax calculation logic for Lucro Presumido.
    Math:
    - IRRF (1.5%): 75.0
    - CSLL (1.0%): 50.0
    - PIS (0.65%): 32.5
    - COFINS (3.0%): 150.0
    - Total: 307.5
    """
    action = "calculate_withholding_tax_liability"
    result = execute_action(action, sample_payload, tenant_context)

    assert result["status"] == "success"
    assert result["gross_value"] == 5000.0
    
    breakdown = result["tax_breakdown"]
    assert breakdown["irrf"] == 75.0
    assert breakdown["csll"] == 50.0
    assert breakdown["pis"] == 32.5
    assert breakdown["cofins"] == 150.0
    assert breakdown["total_withheld"] == 307.5

def test_secondary_actions_and_edge_cases(tenant_context):
    """
    Test 2: Verifies net payout splits and fiscal report syncing.
    Includes Simples Nacional regime where IRRF is 0%.
    """
    # Test Net Payout Split for Simples Nacional
    payout_payload = {
        "invoice_value": 1000.0,
        "tax_regime": "simples_nacional",
        "split_recipient_id": "rec_998877"
    }
    
    # Math for 1000.0: IRRF=0, CSLL=10, PIS=6.5, COFINS=30. Total=46.5. Net=953.5.
    payout_res = execute_action("generate_net_payout_split", payout_payload, tenant_context)
    assert payout_res["net_payout"] == 953.5
    assert payout_res["recipient_id"] == "rec_998877"
    assert "timestamp" in payout_res
    
    # Test Fiscal Compliance Sync
    sync_payload = {"invoice_value": 1000.0}
    sync_res = execute_action("sync_fiscal_compliance_report", sync_payload, tenant_context)
    assert sync_res["synced"] is True
    assert len(sync_res["report_id"]) == 12
    
    # Verify sync fails without token
    sync_res_no_auth = execute_action("sync_fiscal_compliance_report", sync_payload, {})
    assert sync_res_no_auth["synced"] is False

def test_handle_webhook_payment_overdue():
    """
    Test 3: Verifies Asaas webhook processing for overdue payments.
    Logic: 2% fine + 1% interest (proxy calculation).
    """
    webhook_payload = {
        "id": "evt_123",
        "event": "PAYMENT_OVERDUE",
        "value": 1000.0,
        "payment": {"id": "pay_444", "customer": "cus_555"}
    }
    
    # Math: Fine = 20.0, Interest = 1.0 (1000 * 0.01 * 0.1). New total = 1021.0.
    response = handle_webhook("PAYMENT_OVERDUE", webhook_payload, {})
    
    assert response["handled"] is True
    assert response["event_type"] == "PAYMENT_OVERDUE"
    
    calc = response["recalculation"]
    assert calc["fine"] == 20.0
    assert calc["interest"] == 1.0
    assert calc["new_total"] == 1021.0

    # Test unhandled event
    ignored = handle_webhook("PAYMENT_CONFIRMED", {"value": 100}, {})
    assert ignored["handled"] is False
    assert "No automated action required" in ignored["message"]

def test_boundary_and_invalid_inputs(tenant_context):
    """
    Test 4: Resilience against zero values, missing keys, and invalid actions.
    """
    # Zero value resilience
    zero_payload = {"invoice_value": 0, "tax_regime": "lucro_presumido"}
    zero_res = execute_action("calculate_withholding_tax_liability", zero_payload, tenant_context)
    assert zero_res["gross_value"] == 0.0
    assert zero_res["tax_breakdown"]["total_withheld"] == 0.0

    # Missing keys (should default to 0 via .get())
    empty_payload = {}
    empty_res = execute_action("calculate_withholding_tax_liability", empty_payload, tenant_context)
    assert empty_res["gross_value"] == 0.0

    # Invalid action
    with pytest.raises(ValueError, match="Unsupported action: unknown_op"):
        execute_action("unknown_op", {"invoice_value": 100}, tenant_context)

    # Large value precision check
    large_payload = {"invoice_value": 1_000_000.0, "tax_regime": "lucro_presumido"}
    large_res = execute_action("calculate_withholding_tax_liability", large_payload, tenant_context)
    # 1.5% + 1% + 0.65% + 3% = 6.15%
    assert large_res["tax_breakdown"]["total_withheld"] == 61500.0

def test_rounding_precision():
    """Verifies ROUND_HALF_UP behavior for fractional cents."""
    # 100.054 -> 100.05
    # 100.055 -> 100.06
    payload_low = {"invoice_value": 100.054, "tax_regime": "lucro_presumido"}
    payload_high = {"invoice_value": 100.055, "tax_regime": "lucro_presumido"}
    
    res_low = execute_action("calculate_withholding_tax_liability", payload_low, {})
    res_high = execute_action("calculate_withholding_tax_liability", payload_high, {})
    
    assert res_low["gross_value"] == 100.05
    assert res_high["gross_value"] == 100.06

def test_webhook_failure_event():
    """Verifies invoice.payment_failed uses same logic as PAYMENT_OVERDUE."""
    payload = {"value": "2500.00"}
    response = handle_webhook("invoice.payment_failed", payload, {})
    
    # Fine: 2500 * 0.02 = 50.0
    # Interest: 2500 * 0.01 * 0.1 = 2.5
    assert response["handled"] is True
    assert response["recalculation"]["fine"] == 50.0
    assert response["recalculation"]["interest"] == 2.5
    assert response["recalculation"]["new_total"] == 2552.5

def test_fiscal_report_id_determinism(tenant_context):
    """Ensures report IDs are deterministic based on the quantized value."""
    payload = {"invoice_value": 1234.567} # Quantizes to 1234.57
    res1 = execute_action("sync_fiscal_compliance_report", payload, tenant_context)
    res2 = execute_action("sync_fiscal_compliance_report", {"invoice_value": 1234.57}, tenant_context)
    
    assert res1["report_id"] == res2["report_id"]
    assert res1["report_id"] != ""

if __name__ == "__main__":
    pytest.main([__file__])