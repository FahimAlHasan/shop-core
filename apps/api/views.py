"""DRF views with caching, throttling, query optimization, and RBAC."""

from django.core.cache import cache
from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.authtoken.views import ObtainAuthToken
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.api.permissions import IsAdminRoleOrReadOnly, IsOrderOwnerOrAdmin
from apps.api.serializers import (
    CartItemAddSerializer,
    CartSerializer,
    CategorySerializer,
    OrderSerializer,
    ProductSerializer,
)
from apps.cart.models import Cart
from apps.cart.services import CartError, add_item_to_cart
from apps.catalog.models import Category, Product
from apps.orders.models import Order

CATEGORY_CACHE_KEY = "api:active_categories"
CATEGORY_CACHE_TTL_SECONDS = 300


class ThrottledObtainAuthToken(ObtainAuthToken):
    """Rate-limited token authentication endpoint to resist brute-force attempts."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"


class CategoryListCreateAPIView(generics.ListCreateAPIView):
    """Public cached list of active categories; admin-only create."""

    serializer_class = CategorySerializer
    permission_classes = [IsAdminRoleOrReadOnly]

    def get_queryset(self):
        return Category.objects.filter(is_active=True).order_by("name")

    def list(self, request, *args, **kwargs):
        cached = cache.get(CATEGORY_CACHE_KEY)
        if cached is not None:
            return Response(cached)
        response = super().list(request, *args, **kwargs)
        cache.set(CATEGORY_CACHE_KEY, response.data, CATEGORY_CACHE_TTL_SECONDS)
        return response

    def perform_create(self, serializer):
        serializer.save()
        cache.delete(CATEGORY_CACHE_KEY)


class ProductListCreateAPIView(generics.ListCreateAPIView):
    """Public product list with search & category filter; admin-only create."""

    serializer_class = ProductSerializer
    permission_classes = [IsAdminRoleOrReadOnly]

    def get_queryset(self):
        queryset = (
            Product.objects.filter(is_active=True, category__is_active=True)
            .select_related("category")
            .order_by("-created_at")
        )
        search = self.request.query_params.get("q", "").strip()
        if search:
            queryset = queryset.filter(
                Q(name__icontains=search) | Q(sku__icontains=search)
            )
        category_slug = self.request.query_params.get("category", "").strip()
        if category_slug:
            queryset = queryset.filter(category__slug=category_slug)
        return queryset


class ProductDetailAPIView(generics.RetrieveUpdateDestroyAPIView):
    """Retrieve public product details by slug; admin-only updates/deletes."""

    serializer_class = ProductSerializer
    permission_classes = [IsAdminRoleOrReadOnly]
    lookup_field = "slug"

    def get_queryset(self):
        if self.request.user.is_authenticated and self.request.user.is_admin_role:
            return Product.objects.select_related("category")
        return Product.objects.filter(
            is_active=True, category__is_active=True
        ).select_related("category")


class CartDetailAPIView(APIView):
    """Return the authenticated customer's cart with server-calculated totals."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        cart, _ = Cart.objects.get_or_create(user=request.user)
        cart = (
            Cart.objects.filter(pk=cart.pk).prefetch_related("items__product").first()
        )
        return Response(CartSerializer(cart).data)


class CartItemAddAPIView(APIView):
    """Add an item to the authenticated customer's cart (ignores client prices)."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = CartItemAddSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        product = get_object_or_404(
            Product.objects.select_related("category"),
            pk=serializer.validated_data["product_id"],
        )
        cart, _ = Cart.objects.get_or_create(user=request.user)
        try:
            add_item_to_cart(cart, product, serializer.validated_data["quantity"])
        except CartError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        cart = (
            Cart.objects.filter(pk=cart.pk).prefetch_related("items__product").first()
        )
        return Response(CartSerializer(cart).data, status=status.HTTP_200_OK)


class OrderListAPIView(generics.ListAPIView):
    """List only the authenticated user's orders (admins see all orders)."""

    serializer_class = OrderSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        base = Order.objects.prefetch_related("items").order_by("-created_at")
        if self.request.user.is_admin_role:
            return base
        return base.filter(user=self.request.user)


class OrderDetailAPIView(generics.RetrieveAPIView):
    """Retrieve a single order with object-level IDOR protection."""

    serializer_class = OrderSerializer
    permission_classes = [IsAuthenticated, IsOrderOwnerOrAdmin]
    lookup_field = "order_number"
    queryset = Order.objects.prefetch_related("items")
