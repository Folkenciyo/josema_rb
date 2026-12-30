from sqlalchemy.orm import Session

from app.models import DietPlan, TrainingPlan
from app.models.training_plan import PlanStatus


def archive_other_active_plans(db: Session, plan: TrainingPlan | DietPlan) -> None:
    """A client has at most one active plan of each kind: `plan` takes its place.

    Does not commit, so the switch lands together with the change that caused it.
    """
    if plan.status != PlanStatus.ACTIVE or plan.client_id is None:
        return

    db.flush()
    model = type(plan)
    db.query(model).filter(
        model.client_id == plan.client_id,
        model.status == PlanStatus.ACTIVE,
        model.id != plan.id,
    ).update({model.status: PlanStatus.ARCHIVED})
