def test_end_to_end_discovery_hitl_and_isolation(client, sample_customer_sqlite):
    # 1. Kiracı A ve Kiracı B oluştur
    t1_res = client.post("/api/v1/tenants/", json={"company_name": "Tenant A", "preferred_language": "TR"})
    assert t1_res.status_code == 201
    key_a = t1_res.json()["api_key"]

    t2_res = client.post("/api/v1/tenants/", json={"company_name": "Tenant B", "preferred_language": "EN"})
    key_b = t2_res.json()["api_key"]

    # 2. SSRF / Sistem veritabanı erişim koruması testi
    blocked_res = client.post(
        "/api/v1/connections/",
        headers={"X-API-Key": key_a},
        json={"connection_name": "Hack", "dialect": "sqlite", "connection_uri": "sqlite:///./schemaforge.db"},
    )
    assert blocked_res.status_code == 403

    # 3. Geçerli müşteri veritabanını bağla
    conn_res = client.post(
        "/api/v1/connections/",
        headers={"X-API-Key": key_a},
        json={"connection_name": "ERP DB", "dialect": "sqlite", "connection_uri": sample_customer_sqlite},
    )
    assert conn_res.status_code == 201
    conn_id = conn_res.json()["id"]

    # 4. Kiracı izolasyonu doğrulaması (Kiracı B erişememeli)
    iso_res = client.get(f"/api/v1/discovery/{conn_id}/tables", headers={"X-API-Key": key_b})
    assert iso_res.status_code == 404

    # 5. Otonom keşif hattını çalıştır
    run_res = client.post(f"/api/v1/discovery/{conn_id}/run", headers={"X-API-Key": key_a})
    assert run_res.status_code == 200
    assert "X-Process-Time-Ms" in run_res.headers
    summary = run_res.json()
    assert summary["tables_discovered"] == 2
    assert summary["inferred_relationships"] == 1
    assert summary["artifacts_generated"] == 4

    # 6. Human-in-the-Loop sütun onayı ve 0 maliyetli çıktı yenileme
    tables = client.get(f"/api/v1/discovery/{conn_id}/tables", headers={"X-API-Key": key_a}).json()
    first_col_id = tables[0]["columns"][0]["id"]
    patch_res = client.patch(
        f"/api/v1/discovery/columns/{first_col_id}/verify",
        headers={"X-API-Key": key_a},
        json={"business_term_tr": "Onaylı Müşteri No", "is_verified": True},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["is_verified"] is True

    regen_res = client.post(f"/api/v1/discovery/{conn_id}/regenerate-artifacts", headers={"X-API-Key": key_a})
    assert regen_res.status_code == 200
    artifacts = regen_res.json()
    assert artifacts[0]["version"] == 2

    # 7. Doğrudan dosya indirme uç noktasını doğrula
    dl_res = client.get(f"/api/v1/discovery/artifacts/{artifacts[0]['id']}/download", headers={"X-API-Key": key_a})
    assert dl_res.status_code == 200
    assert "attachment;" in dl_res.headers["content-disposition"]
