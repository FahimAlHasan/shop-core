"""URL routes for storefront catalog and admin product/category CRUD."""

from django.urls import path

from apps.catalog import views

app_name = "catalog"

urlpatterns = [
    path("", views.product_list_view, name="product_list"),
    path("categories/add/", views.category_create_view, name="category_add"),
    path(
        "categories/<int:pk>/edit/",
        views.category_update_view,
        name="category_edit",
    ),
    path(
        "categories/<int:pk>/delete/",
        views.category_delete_view,
        name="category_delete",
    ),
    path("products/add/", views.product_create_view, name="product_add"),
    path(
        "products/<int:pk>/edit/",
        views.product_update_view,
        name="product_edit",
    ),
    path(
        "products/<int:pk>/delete/",
        views.product_delete_view,
        name="product_delete",
    ),
    path(
        "products/<int:pk>/images/add/",
        views.product_image_upload_view,
        name="product_image_add",
    ),
    path(
        "images/<int:pk>/delete/",
        views.product_image_delete_view,
        name="product_image_delete",
    ),
    path("<slug:slug>/", views.product_detail_view, name="product_detail"),
]
