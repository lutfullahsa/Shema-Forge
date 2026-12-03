import hmac
import secrets
from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Tenant
from app.schemas import TenantCreate, TenantResponse

router = APIRouter(prefix="/tenants", tags=["Tenants & Auth"])


def get_current_tenant(
    x_api_key: str = Header(..., description="Müşteriye özel API Anahtarı (X-API-Key)"),
    db: Session = Depends(get_db),
) -> Tenant:
    """Tüm veri kaynağı ve keşif uç noktalarında çok kiracılı (multi-tenant) izolasyon sağlar."""
    clean_key = x_api_key.strip()
    tenant = db.query(Tenant).filter(Tenant.api_key == clean_key, Tenant.is_active.is_(True)).first()
    if not tenant or not hmac.compare_digest(tenant.api_key, clean_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or inactive X-API-Key header.",
        )
    return tenant


@router.post("/", response_model=TenantResponse, status_code=status.HTTP_201_CREATED)
def register_tenant(payload: TenantCreate, db: Session = Depends(get_db)):
    """Yeni bir SaaS müşteri hesabı (Tenant) ve benzersiz API anahtarı oluşturur."""
    generated_key = f"sf_live_{secrets.token_hex(24)}"
    new_tenant = Tenant(
        company_name=payload.company_name.strip(),
        api_key=generated_key,
        preferred_language=payload.preferred_language.upper(),
    )
    db.add(new_tenant)
    db.commit()
    db.refresh(new_tenant)
    return new_tenant


@router.get("/me", response_model=TenantResponse)
def get_my_tenant_profile(current_tenant: Tenant = Depends(get_current_tenant)):
    """Mevcut API anahtarına bağlı şirket profilini döndürür."""
    return current_tenant
@router.post("/upgrade", response_model=TenantResponse)
def upgrade_tenant_plan(
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    """Müşteri hesabını Pro plana yükselterek tam semantik katalog ve yönetilen yürütme yetkisi açar."""
    current_tenant.plan_tier = "pro"
    db.commit()
    db.refresh(current_tenant)
    return current_tenant