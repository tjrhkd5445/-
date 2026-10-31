"""기공개 relative-v1의 공개 시점 스냅샷을 재현하는 테스트 전용 의존성."""
from unittest.mock import patch


def preserve_v1(test, engine):
    original = engine.dependency
    def dependency(name):
        module = original(name)
        if name == '상대판정':
            module.active = module.legacy_active
            module.publication = module.legacy_publication
            module.publication_rule = lambda: module.RULE
        return module
    patcher = patch.object(engine, 'dependency', side_effect=dependency)
    patcher.start()
    test.addCleanup(patcher.stop)


def install_v1(engine):
    """옛 D10/v1 테스트 엔진만 명시적으로 당시 공개 경로로 고정한다."""
    if not hasattr(engine, 'publish_event') or hasattr(engine, '_production_dependency'):
        return engine
    original = engine.dependency
    engine._production_dependency = original
    def dependency(name):
        module = original(name)
        if name == '상대판정':
            module.active = module.legacy_active
            module.publication = module.legacy_publication
            module.publication_rule = lambda: module.RULE
        return module
    engine.dependency = dependency
    return engine
