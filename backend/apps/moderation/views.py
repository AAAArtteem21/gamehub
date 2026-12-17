from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Report
from .services import (
    ReportDuplicate,
    ReportRateLimited,
    ReportTargetNotFound,
    ReportValidationError,
    create_report,
)
from .serializers import ReportCreateSerializer, ReportSerializer


class ReportCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = ReportCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            report = create_report(reporter=request.user, **serializer.validated_data)
        except ReportRateLimited as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        except ReportDuplicate as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_409_CONFLICT,
            )
        except ReportTargetNotFound as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_404_NOT_FOUND,
            )
        except ReportValidationError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(ReportSerializer(report).data, status=status.HTTP_201_CREATED)


class MyReportsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        reports = (
            Report.objects.filter(reporter=request.user)
            .select_related("target_user", "target_clan")
            .order_by("-created_at")[:50]
        )
        return Response(ReportSerializer(reports, many=True).data)
