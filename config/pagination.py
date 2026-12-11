from rest_framework.pagination import PageNumberPagination


class StandardResultsSetPagination(PageNumberPagination):
    """Paginatsiya: standart 10 ta, ?page_size=N orqali (100 gacha) o'zgartirish mumkin."""

    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 100
