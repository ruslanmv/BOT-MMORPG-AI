#pragma once
#include <vector>
class App;  class CAR;
bool srAiOn();  // SR_AI=1
void srAiInputs(App* app, CAR& car, std::vector<float>& in, double dt, bool waiting);
