"""Import every model so SQLAlchemy metadata (and Alembic autogenerate) sees all tables."""

from app.models.ai import (
    AgentCheckpoint,
    AgentCheckpointWrite,
    AgentWorkflow,
    DocumentChunk,
    LLMProviderConfig,
    LLMUsageLog,
    ModelEvaluation,
    PromptVersion,
    RetrievalDocument,
)
from app.models.assessment import (
    AssessmentAttempt,
    AssessmentFeedback,
    AssessmentResult,
    AssessmentSubmission,
    Challenge,
    ChallengeRubric,
    ChallengeTemplate,
    ChallengeTestCase,
)
from app.models.career import (
    CareerRequiredSkill,
    CareerTrack,
    JobDescription,
    Occupation,
    Skill,
    SkillCategory,
    SkillPrerequisite,
)
from app.models.evidence import (
    GithubConnection,
    GithubRepository,
    PortfolioProject,
    ProjectMilestone,
    ProjectSubmission,
    SkillEvidence,
    SkillStatus,
    UserSkill,
)
from app.models.interview import InterviewSession
from app.models.learning import LearningMilestone, LearningPath, LearningProgress, LearningResource, Recommendation
from app.models.system import (
    ActivityEvent,
    ApplicationSetting,
    AuditLog,
    BackgroundJob,
    CareerPassport,
    ExportedReport,
    Notification,
    ShareLink,
)
from app.models.user import (
    AuthToken,
    ProfileItem,
    Role,
    User,
    UserDocument,
    UserPreferences,
    UserProfile,
    UserRole,
    UserSession,
)

__all__ = [name for name in dir() if not name.startswith("_")]
