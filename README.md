# Asaas-Tax-Retainer-Compliance-Engine (ASAAS)

Automates the calculation and withholding of federal taxes (IRRF, CSLL, PIS, COFINS) on B2B invoices, ensuring precise net-payout reconciliation and automated NFS-e issuance via Asaas API.

- **Live Cloud Console & OAuth Install:** https://www.cronorio.com.br/platform-hub/apps/asaas/asaas-tax-retainer-compliance-engine
- **REST Execution Endpoint:** `https://www.cronorio.com.br/platform-hub/api/asaas/asaas-tax-retainer-compliance-engine/execute`
- **Webhook Receiver:** `https://www.cronorio.com.br/platform-hub/webhooks/asaas/asaas-tax-retainer-compliance-engine`
- **Commercial License (Stripe / PIX):** https://www.cronorio.com.br/venture-studio/apps/asaas-tax-retainer-compliance-engine/checkout.php?plan=Pro&amount=79

## Run Tests Locally
```bash
pytest test_handler.py -v
```
