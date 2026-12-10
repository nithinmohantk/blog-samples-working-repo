// Q: which modifier combinations and declarations does `closed` refuse? Every line below is expected to be an error.
var instance = new Plain();

public closed class Plain;
public closed sealed class WithSealed;
public closed abstract class WithAbstract;
public closed static class WithStatic;
public closed interface IShape;
public closed struct ValueShape;
public closed record struct RecordValueShape;
