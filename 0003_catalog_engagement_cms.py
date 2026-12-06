"""Catalog (11), engagement (6) and CMS (3) tables.

Revision ID: 0003_catalog
Revises: 0002_identity_system
Create Date: 2024-01-01 00:02:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql as pg

revision: str = "0003_catalog"
down_revision: str | None = "0002_identity_system"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SEARCH_VECTOR_SQL = (
    "setweight(to_tsvector('english', coalesce(name,'')), 'A') || "
    "setweight(to_tsvector('english', coalesce(short_desc,'')), 'B') || "
    "setweight(to_tsvector('english', coalesce(description,'')), 'C')"
)

TRIGGERED = (
    "categories", "brands", "products", "product_variants", "product_options",
    "product_option_values", "product_images", "tags", "wishlists",
    "wishlist_items", "reviews", "review_votes", "product_questions",
    "product_answers", "cms_pages", "banners", "faqs",
)


def _ts() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    ]


def upgrade() -> None:
    # ======================================================= CATALOG ========
    op.create_table(
        "categories",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("parent_id", pg.UUID(as_uuid=True), nullable=True),
        sa.Column("slug", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("image_url", sa.Text(), nullable=True),
        sa.Column("path", sa.Text(), nullable=False, server_default=""),
        sa.Column("depth", sa.SmallInteger(), nullable=False, server_default="0"),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.Text(), nullable=False, server_default="active"),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        *_ts(),
        sa.ForeignKeyConstraint(["parent_id"], ["categories.id"],
                                name="fk_categories_parent_id_categories", ondelete="RESTRICT"),
        sa.UniqueConstraint("slug", name="uq_categories_slug"),
        sa.CheckConstraint("status IN ('active','hidden','archived')",
                           name="ck_categories_categories_status"),
        sa.CheckConstraint("depth >= 0 AND depth <= 4",
                           name="ck_categories_categories_depth_range"),
    )
    op.create_index("ix_categories_parent_id", "categories", ["parent_id"])
    op.create_index("ix_categories_path", "categories", ["path"])
    op.create_index("ix_categories_status_position", "categories", ["status", "position"])

    op.create_table(
        "brands",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("slug", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("logo_url", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False, server_default="active"),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        *_ts(),
        sa.UniqueConstraint("slug", name="uq_brands_slug"),
        sa.CheckConstraint("status IN ('active','hidden','archived')",
                           name="ck_brands_brands_status"),
    )
    op.create_index("ix_brands_status", "brands", ["status"])

    op.create_table(
        "products",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("category_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("brand_id", pg.UUID(as_uuid=True), nullable=True),
        sa.Column("slug", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("short_desc", sa.Text(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("specs", pg.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("status", sa.Text(), nullable=False, server_default="draft"),
        sa.Column("rating_avg", sa.Numeric(3, 2), nullable=False, server_default="0"),
        sa.Column("rating_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("search_vector", pg.TSVECTOR(),
                  sa.Computed(SEARCH_VECTOR_SQL, persisted=True), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        *_ts(),
        sa.ForeignKeyConstraint(["category_id"], ["categories.id"],
                                name="fk_products_category_id_categories", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["brand_id"], ["brands.id"],
                                name="fk_products_brand_id_brands", ondelete="RESTRICT"),
        sa.UniqueConstraint("slug", name="uq_products_slug"),
        sa.CheckConstraint("status IN ('draft','active','archived')",
                           name="ck_products_products_status"),
        sa.CheckConstraint("rating_avg >= 0 AND rating_avg <= 5",
                           name="ck_products_products_rating_range"),
        sa.CheckConstraint("rating_count >= 0",
                           name="ck_products_products_rating_count_non_negative"),
    )
    op.create_index("ix_products_category_id_status", "products", ["category_id", "status"])
    op.create_index("ix_products_brand_id", "products", ["brand_id"])
    op.create_index("ix_products_status_created_at", "products", ["status", "created_at"])
    op.create_index("ix_products_search_vector", "products", ["search_vector"], postgresql_using="gin")
    op.create_index("ix_products_name_trgm", "products", ["name"],
                    postgresql_using="gin", postgresql_ops={"name": "gin_trgm_ops"})
    op.create_index("ix_products_specs", "products", ["specs"], postgresql_using="gin")

    op.create_table(
        "product_variants",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("product_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("sku", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("price_cents", sa.BigInteger(), nullable=False),
        sa.Column("compare_at_cents", sa.BigInteger(), nullable=True),
        sa.Column("weight_grams", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("barcode", sa.Text(), nullable=True),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        *_ts(),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"],
                                name="fk_product_variants_product_id_products", ondelete="CASCADE"),
        sa.UniqueConstraint("sku", name="uq_product_variants_sku"),
        sa.CheckConstraint("price_cents >= 0",
                           name="ck_product_variants_product_variants_price_non_negative"),
        sa.CheckConstraint("compare_at_cents IS NULL OR compare_at_cents >= price_cents",
                           name="ck_product_variants_product_variants_compare_at_gte_price"),
        sa.CheckConstraint("weight_grams >= 0",
                           name="ck_product_variants_product_variants_weight_non_negative"),
    )
    op.create_index("ix_product_variants_product_id", "product_variants", ["product_id"])
    op.create_index("ix_product_variants_price_cents", "product_variants", ["price_cents"])
    op.create_index("uq_product_variants_one_default", "product_variants", ["product_id"],
                    unique=True, postgresql_where=sa.text("is_default AND deleted_at IS NULL"))

    op.create_table(
        "product_options",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("product_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        *_ts(),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"],
                                name="fk_product_options_product_id_products", ondelete="CASCADE"),
        sa.UniqueConstraint("product_id", "name", name="uq_product_options_product_id_name"),
    )
    op.create_index("ix_product_options_product_id", "product_options", ["product_id"])

    op.create_table(
        "product_option_values",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("option_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        *_ts(),
        sa.ForeignKeyConstraint(["option_id"], ["product_options.id"],
                                name="fk_product_option_values_option_id_product_options",
                                ondelete="CASCADE"),
        sa.UniqueConstraint("option_id", "value", name="uq_product_option_values_option_id_value"),
    )
    op.create_index("ix_product_option_values_option_id", "product_option_values", ["option_id"])

    op.create_table(
        "variant_option_values",
        sa.Column("variant_id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("option_value_id", pg.UUID(as_uuid=True), primary_key=True),
        sa.ForeignKeyConstraint(["variant_id"], ["product_variants.id"],
                                name="fk_variant_option_values_variant_id_product_variants",
                                ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["option_value_id"], ["product_option_values.id"],
                                name="fk_variant_option_values_option_value_id_product_option_values",
                                ondelete="CASCADE"),
    )
    op.create_index("ix_variant_option_values_option_value_id", "variant_option_values",
                    ["option_value_id"])

    op.create_table(
        "product_images",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("product_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("variant_id", pg.UUID(as_uuid=True), nullable=True),
        sa.Column("storage_key", sa.Text(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("alt_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("content_type", sa.Text(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("size_bytes", sa.BigInteger(), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        *_ts(),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"],
                                name="fk_product_images_product_id_products", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["variant_id"], ["product_variants.id"],
                                name="fk_product_images_variant_id_product_variants",
                                ondelete="SET NULL"),
        sa.CheckConstraint("size_bytes IS NULL OR size_bytes > 0",
                           name="ck_product_images_product_images_size_positive"),
        sa.CheckConstraint("content_type IN ('image/jpeg','image/png','image/webp','image/avif')",
                           name="ck_product_images_product_images_content_type"),
    )
    op.create_index("ix_product_images_product_id_position", "product_images",
                    ["product_id", "position"])
    op.create_index("ix_product_images_variant_id", "product_images", ["variant_id"])
    op.create_index("uq_product_images_one_primary", "product_images", ["product_id"],
                    unique=True, postgresql_where=sa.text("is_primary"))

    op.create_table(
        "tags",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("slug", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        *_ts(),
        sa.UniqueConstraint("slug", name="uq_tags_slug"),
    )

    op.create_table(
        "product_tags",
        sa.Column("product_id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("tag_id", pg.UUID(as_uuid=True), primary_key=True),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"],
                                name="fk_product_tags_product_id_products", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tag_id"], ["tags.id"],
                                name="fk_product_tags_tag_id_tags", ondelete="CASCADE"),
    )
    op.create_index("ix_product_tags_tag_id", "product_tags", ["tag_id"])

    op.create_table(
        "product_embeddings",
        sa.Column("product_id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("embedding", Vector(768), nullable=True),
        sa.Column("content_hash", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"],
                                name="fk_product_embeddings_product_id_products",
                                ondelete="CASCADE"),
    )
    op.execute(
        "CREATE INDEX ix_product_embeddings_hnsw ON product_embeddings "
        "USING hnsw (embedding vector_cosine_ops)"
    )

    # ==================================================== ENGAGEMENT ========
    op.create_table(
        "wishlists",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("customer_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.Text(), nullable=False, server_default="Default"),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        *_ts(),
        sa.ForeignKeyConstraint(["customer_id"], ["users.id"],
                                name="fk_wishlists_customer_id_users", ondelete="CASCADE"),
        sa.UniqueConstraint("customer_id", "name", name="uq_wishlists_customer_id_name"),
    )

    op.create_table(
        "wishlist_items",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("wishlist_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("product_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("variant_id", pg.UUID(as_uuid=True), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        *_ts(),
        sa.ForeignKeyConstraint(["wishlist_id"], ["wishlists.id"],
                                name="fk_wishlist_items_wishlist_id_wishlists", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"],
                                name="fk_wishlist_items_product_id_products", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["variant_id"], ["product_variants.id"],
                                name="fk_wishlist_items_variant_id_product_variants",
                                ondelete="CASCADE"),
        sa.UniqueConstraint("wishlist_id", "product_id", "variant_id",
                            name="uq_wishlist_items_product_variant"),
    )
    op.create_index("ix_wishlist_items_wishlist_id", "wishlist_items", ["wishlist_id"])
    op.create_index("ix_wishlist_items_product_id", "wishlist_items", ["product_id"])

    op.create_table(
        "reviews",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("product_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("customer_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("rating", sa.SmallInteger(), nullable=False),
        sa.Column("title", sa.Text(), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="pending"),
        sa.Column("is_verified_purchase", sa.Boolean(), nullable=False,
                  server_default=sa.text("false")),
        sa.Column("helpful_count", sa.SmallInteger(), nullable=False, server_default="0"),
        sa.Column("moderated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("moderated_by_user_id", pg.UUID(as_uuid=True), nullable=True),
        *_ts(),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"],
                                name="fk_reviews_product_id_products", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["customer_id"], ["users.id"],
                                name="fk_reviews_customer_id_users", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["moderated_by_user_id"], ["users.id"],
                                name="fk_reviews_moderated_by_user_id_users", ondelete="SET NULL"),
        sa.UniqueConstraint("product_id", "customer_id",
                            name="uq_reviews_product_id_customer_id"),
        sa.CheckConstraint("rating >= 1 AND rating <= 5", name="ck_reviews_reviews_rating_range"),
        sa.CheckConstraint("status IN ('pending','approved','rejected','flagged')",
                           name="ck_reviews_reviews_status"),
        sa.CheckConstraint("helpful_count >= 0",
                           name="ck_reviews_reviews_helpful_count_non_negative"),
    )
    op.create_index("ix_reviews_product_id_status", "reviews", ["product_id", "status"])
    op.create_index("ix_reviews_customer_id", "reviews", ["customer_id"])

    op.create_table(
        "review_votes",
        sa.Column("review_id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("customer_id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("is_helpful", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        *_ts(),
        sa.ForeignKeyConstraint(["review_id"], ["reviews.id"],
                                name="fk_review_votes_review_id_reviews", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["customer_id"], ["users.id"],
                                name="fk_review_votes_customer_id_users", ondelete="CASCADE"),
    )

    op.create_table(
        "product_questions",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("product_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("customer_id", pg.UUID(as_uuid=True), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="pending"),
        *_ts(),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"],
                                name="fk_product_questions_product_id_products", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["customer_id"], ["users.id"],
                                name="fk_product_questions_customer_id_users", ondelete="SET NULL"),
        sa.CheckConstraint("status IN ('pending','published','rejected')",
                           name="ck_product_questions_product_questions_status"),
    )
    op.create_index("ix_product_questions_product_id_status", "product_questions",
                    ["product_id", "status"])

    op.create_table(
        "product_answers",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("question_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("author_user_id", pg.UUID(as_uuid=True), nullable=True),
        sa.Column("is_staff_answer", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="pending"),
        *_ts(),
        sa.ForeignKeyConstraint(["question_id"], ["product_questions.id"],
                                name="fk_product_answers_question_id_product_questions",
                                ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["author_user_id"], ["users.id"],
                                name="fk_product_answers_author_user_id_users", ondelete="SET NULL"),
        sa.CheckConstraint("status IN ('pending','published','rejected')",
                           name="ck_product_answers_product_answers_status"),
    )
    op.create_index("ix_product_answers_question_id", "product_answers", ["question_id"])

    # =========================================================== CMS ========
    op.create_table(
        "cms_pages",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("slug", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("body_html", sa.Text(), nullable=False, server_default=""),
        sa.Column("meta_title", sa.Text(), nullable=True),
        sa.Column("meta_description", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False, server_default="draft"),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_by_user_id", pg.UUID(as_uuid=True), nullable=True),
        *_ts(),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"],
                                name="fk_cms_pages_updated_by_user_id_users", ondelete="SET NULL"),
        sa.UniqueConstraint("slug", name="uq_cms_pages_slug"),
        sa.CheckConstraint("status IN ('draft','published','archived')",
                           name="ck_cms_pages_cms_pages_status"),
    )
    op.create_index("ix_cms_pages_status", "cms_pages", ["status"])

    op.create_table(
        "banners",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("placement", sa.Text(), nullable=False),
        sa.Column("headline", sa.Text(), nullable=False),
        sa.Column("subheadline", sa.Text(), nullable=True),
        sa.Column("image_url", sa.Text(), nullable=True),
        sa.Column("cta_label", sa.Text(), nullable=True),
        sa.Column("cta_href", sa.Text(), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        *_ts(),
        sa.CheckConstraint(
            "placement IN ('home_hero','home_secondary','category_top','sitewide_strip')",
            name="ck_banners_banners_placement"),
        sa.CheckConstraint("ends_at IS NULL OR starts_at IS NULL OR ends_at > starts_at",
                           name="ck_banners_banners_window_valid"),
    )
    op.create_index("ix_banners_placement_active", "banners", ["placement", "is_active"])

    op.create_table(
        "faqs",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("category", sa.Text(), nullable=False, server_default="General"),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_published", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        *_ts(),
    )
    op.create_index("ix_faqs_category_position", "faqs", ["category", "position"])

    for table in TRIGGERED:
        op.execute(
            f"CREATE TRIGGER trg_{table}_updated_at BEFORE UPDATE ON {table} "
            f"FOR EACH ROW EXECUTE FUNCTION set_updated_at()"
        )


def downgrade() -> None:
    for table in TRIGGERED:
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_updated_at ON {table}")

    op.drop_table("faqs")
    op.drop_table("banners")
    op.drop_table("cms_pages")
    op.drop_table("product_answers")
    op.drop_table("product_questions")
    op.drop_table("review_votes")
    op.drop_table("reviews")
    op.drop_table("wishlist_items")
    op.drop_table("wishlists")
    op.drop_table("product_embeddings")
    op.drop_table("product_tags")
    op.drop_table("tags")
    op.drop_table("product_images")
    op.drop_table("variant_option_values")
    op.drop_table("product_option_values")
    op.drop_table("product_options")
    op.drop_table("product_variants")
    op.drop_table("products")
    op.drop_table("brands")
    op.drop_table("categories")