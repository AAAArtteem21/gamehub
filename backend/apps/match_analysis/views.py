from rest_framework import permissions, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import MatchAnalysis
from .serializers import MatchAnalysisSerializer,CreateDotaAnalystSerializer,CreateFaceitAnalysisSerializer
from .services.pipeline import run_dota_analysis, run_faceit_analysis

def resolve_steam32(user) -> int | None:
    """
    UserProfile.steam_id может быть steam64 или steam32.
    OpenDota account_id = steam32.
    """
    profile = getattr(user, "profile", None)
    raw = None
    if profile is not None:
        raw = (profile.steam_id or "").strip()

    if raw:
        try:
            n = int(raw)
            if n >= 76561197960265728:
                return n - 76561197960265728
            if n > 0:
                return n
        except ValueError:
            pass

    try:
        social = user.social_auth.filter(provider="steam").first()
        if social and social.uid:
            steam64 = int(social.uid)
            return steam64 - 76561197960265728
    except Exception:
        pass

    return None

class CreateDotaAnalysisView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        try:
            ser = CreateDotaAnalystSerializer(data=request.data)
            ser.is_valid(raise_exception=True)
            match_id = str(ser.validated_data["match_id"]).strip()

            hint = {
                k: ser.validated_data[k]
                for k in ("kills", "deaths", "assists", "gpm", "xpm", "last_hits", "won")
                if k in ser.validated_data and ser.validated_data.get(k) is not None
            }

            steam32 = resolve_steam32(request.user)
            if not steam32:
                return Response(
                    {"detail": "Не привязан Steam / steam32"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            analysis, created = MatchAnalysis.objects.get_or_create(
                user=request.user,
                platform=MatchAnalysis.Platform.OPENDOTA,
                external_match_id=match_id,
                defaults={"game": "dota2", "status": MatchAnalysis.Status.PENDING},
            )

            snap = analysis.input_snapshot or {}
            match = snap.get("match") or {}
            report = analysis.report_json or {}
            stats = report.get("match_stats") or {}

            has_stats = analysis.status == MatchAnalysis.Status.READY and (
                match.get("kills") is not None
                or stats.get("kills") is not None
                or match.get("gpm") is not None
                or stats.get("gpm") is not None
            )

            if not created and has_stats:
                return Response(MatchAnalysisSerializer(analysis).data)

            analysis.status = MatchAnalysis.Status.PENDING
            analysis.input_snapshot = {}
            analysis.report_json = {}
            analysis.error_message = ""
            analysis.model_name = ""
            analysis.finished_at = None
            analysis.save(
                update_fields=[
                    "status",
                    "input_snapshot",
                    "report_json",
                    "error_message",
                    "model_name",
                    "finished_at",
                ]
            )

            analysis = run_dota_analysis(analysis, steam32, hint=hint)

            if analysis.status == MatchAnalysis.Status.FAILED:
                return Response(
                    MatchAnalysisSerializer(analysis).data,
                    status=status.HTTP_400_BAD_REQUEST,
                )
            return Response(MatchAnalysisSerializer(analysis).data)

        except ValidationError as e:
            return Response(
                {"detail": e.detail if hasattr(e, "detail") else str(e)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as e:
            import traceback

            traceback.print_exc()
            return Response(
                {"detail": str(e), "type": type(e).__name__},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

class MatchAnalysisDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self,request,pk):
        try:
            a = MatchAnalysis.objects.get(pk=pk, user=request.user)
        except MatchAnalysis.DoesNotExist:
            return Response({"detail": "Не найдено"}, status=404)
        return Response(MatchAnalysisSerializer(a).data)


class MyDotaAnalysesView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        qs = MatchAnalysis.objects.filter(
            user=request.user, platform=MatchAnalysis.Platform.OPENDOTA
        )[:30]
        return Response(MatchAnalysisSerializer(qs, many=True).data)

def resolve_faceit_player_id(user) -> str | None:
    profile = getattr(user, "profile", None)
    if profile is None:
        return None
    accs = getattr(profile, "accounts", None)
    if accs is None:
        return None
    acc = accs.filter(platform__iexact="faceit").first()
    if not acc:
        return None
    return (
        getattr(acc, "external_id", None)
        or getattr(acc, "player_id", None)
        or getattr(acc, "account_id", None)
        or getattr(acc, "uid", None)
    )


def fetch_faceit_match_payload(match_id: str) -> dict | None:
    """Тот же состав, что MatchParticipantsView._faceit_participants."""
    from apps.profiles.integrations.faceit_client import FaceitClient, FaceitError
    from apps.profiles.models import GameAccount

    try:
        client = FaceitClient()
        detail = client.get_match(match_id)
    except Exception:
        return None

    teams = detail.get("teams") or {}
    f1 = teams.get("faction1") or {}
    f2 = teams.get("faction2") or {}
    results = detail.get("results") or {}
    score = results.get("score") or {}

    per_player = {}
    try:
        stats_payload = client.get_match_stats(match_id)
        for rnd in stats_payload.get("rounds") or []:
            for team in rnd.get("teams") or []:
                for p in team.get("players") or []:
                    pid = p.get("player_id")
                    if not pid:
                        continue
                    st = p.get("player_stats") or {}
                    if pid not in per_player:
                        per_player[pid] = {
                            "kills": 0, "deaths": 0, "assists": 0,
                            "headshots": 0, "mvps": 0,
                        }
                    per_player[pid]["kills"] += int(st.get("Kills") or st.get("kills") or 0)
                    per_player[pid]["deaths"] += int(st.get("Deaths") or st.get("deaths") or 0)
                    per_player[pid]["assists"] += int(st.get("Assists") or st.get("assists") or 0)
                    per_player[pid]["headshots"] += int(
                        st.get("Headshots") or st.get("headshots") or 0
                    )
                    per_player[pid]["mvps"] += int(st.get("MVPs") or st.get("mvps") or 0)
    except Exception:
        pass

    def pack_roster(roster, team_key):
        out = []
        for p in roster or []:
            pid = p.get("player_id")
            nick = p.get("nickname") or "?"
            st = per_player.get(pid) or {}
            k, d, a = st.get("kills", 0), st.get("deaths", 0), st.get("assists", 0)

            gh = GameAccount.objects.filter(
                platform="faceit", external_id__iexact=nick
            ).select_related("user").first()
            if not gh and pid:
                gh = GameAccount.objects.filter(
                    platform="faceit", extra_stats__player_id=pid
                ).select_related("user").first()

            out.append({
                "player_id": pid,
                "nickname": nick,
                "display_name": nick,
                "avatar": p.get("avatar"),
                "team": team_key,
                "kda": f"{k}/{d}/{a}",
                "headshots": st.get("headshots", 0),
                "mvps": st.get("mvps", 0),
                "is_gamehub_user": bool(gh),
                "gamehub_user_id": gh.user_id if gh else None,
            })
        return out

    participants = (
        pack_roster(f1.get("roster") or f1.get("players"), "faction1")
        + pack_roster(f2.get("roster") or f2.get("players"), "faction2")
    )

    map_name = None
    voting = detail.get("voting") or {}
    if isinstance(voting.get("map"), dict):
        map_name = (voting["map"].get("pick") or [None])[0]
    map_name = map_name or detail.get("map") or (detail.get("entity") or {}).get("name")

    return {
        "match_id": match_id,
        "participants": participants,
        "map": map_name,
        "faction1_name": f1.get("name") or "Team 1",
        "faction2_name": f2.get("name") or "Team 2",
        "faction1_score": score.get("faction1"),
        "faction2_score": score.get("faction2"),
        "winner": results.get("winner"),
        "competition": detail.get("competition_name") or detail.get("competition") or "",
    }


class CreateFaceitAnalysisView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        try:
            ser = CreateFaceitAnalysisSerializer(data=request.data)
            ser.is_valid(raise_exception=True)
            match_id = str(ser.validated_data["match_id"]).strip()

            hint = {
                k: ser.validated_data[k]
                for k in (
                    "kills",
                    "deaths",
                    "assists",
                    "kda",
                    "kd",
                    "headshots",
                    "mvps",
                    "map",
                    "won",
                )
                if k in ser.validated_data and ser.validated_data.get(k) is not None
            }

            faceit_pid = resolve_faceit_player_id(request.user)
            payload = fetch_faceit_match_payload(match_id)

            analysis, created = MatchAnalysis.objects.get_or_create(
                user=request.user,
                platform=MatchAnalysis.Platform.FACEIT,
                external_match_id=match_id,
                defaults={"game": "cs2", "status": MatchAnalysis.Status.PENDING},
            )

            snap = analysis.input_snapshot or {}
            match = snap.get("match") or {}
            stats = (analysis.report_json or {}).get("match_stats") or {}
            has_stats = analysis.status == MatchAnalysis.Status.READY and (
                match.get("kills") is not None or stats.get("kills") is not None
            )
            if not created and has_stats:
                return Response(MatchAnalysisSerializer(analysis).data)

            analysis.status = MatchAnalysis.Status.PENDING
            analysis.input_snapshot = {}
            analysis.report_json = {}
            analysis.error_message = ""
            analysis.model_name = ""
            analysis.finished_at = None
            analysis.save(
                update_fields=[
                    "status",
                    "input_snapshot",
                    "report_json",
                    "error_message",
                    "model_name",
                    "finished_at",
                ]
            )

            analysis = run_faceit_analysis(
                analysis,
                payload=payload,
                faceit_player_id=faceit_pid,
                gamehub_user_id=request.user.id,
                recent=[],
                hint=hint,
            )

            if analysis.status == MatchAnalysis.Status.FAILED:
                return Response(
                    MatchAnalysisSerializer(analysis).data,
                    status=status.HTTP_400_BAD_REQUEST,
                )
            return Response(MatchAnalysisSerializer(analysis).data)

        except ValidationError as e:
            return Response(
                {"detail": e.detail if hasattr(e, "detail") else str(e)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except Exception as e:
            import traceback

            traceback.print_exc()
            return Response(
                {"detail": str(e), "type": type(e).__name__},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )